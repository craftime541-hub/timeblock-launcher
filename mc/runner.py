"""Preparación del comando de lanzamiento de una instancia."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .auth import offline_uuid
from .launch import build_command, check_java, make_classpath, resolve_java
from .storage import AppPaths, DataPaths
from .version import FEATURES, ensure_version_files, resolve_version


@dataclass
class LaunchPlan:
    command: list[str]
    cwd: Path

    @property
    def program(self) -> str:
        return self.command[0]

    @property
    def args(self) -> list[str]:
        return self.command[1:]


def _loader_provides_client(version: dict) -> bool:
    """True si el classpath ya trae un cliente parcheado.

    NeoForge no lo declara en ``libraries``: lo localiza con
    ``-DlibraryDirectory`` y su propio ``GameLocator``. Forge moderno sí lo
    declara como ``net.minecraftforge:forge:<ver>:client``.
    """
    main_class = version.get("mainClass", "")
    if main_class.startswith("net.neoforged."):
        return True
    # Forge 1.17-1.20.x (BootstrapLauncher) gestiona el cliente vía módulos;
    # añadir el jar base en -cp causa conflictos de resolución JPMS.
    if main_class == "cpw.mods.bootstraplauncher.BootstrapLauncher":
        return True

    for lib in version.get("libraries", []):
        name = lib.get("name", "")
        parts = name.split(":")
        if len(parts) >= 4 and parts[3] == "client":
            return True
        artifact = (lib.get("downloads") or {}).get("artifact") or {}
        if "minecraft-client-patched" in artifact.get("path", ""):
            return True
    return False


def prepare_launch(
    app: AppPaths,
    instance,
    java: str | None = None,
    verify_assets: bool = True,
    workers: int = 16,
    log: Callable[[str], None] | None = None,
    on_progress=None,
    account: dict | None = None,
) -> LaunchPlan:
    resolved = resolve_version(app, instance.version_id)

    java_info = resolved.data.get("javaVersion") or {}
    required = java_info.get("majorVersion")
    component = java_info.get("component")
    try:
        java_executable = resolve_java(
            instance.java or java,
            required=required,
            component=component,
            app=app,
            log=log,
            on_progress=on_progress,
        )
    except SystemExit as exc:
        raise RuntimeError(str(exc)) from exc
    check_java(java_executable, required)

    prepared = ensure_version_files(
        app,
        resolved,
        with_assets=verify_assets,
        workers=workers,
        log=log,
        on_progress=on_progress,
        game_dir=instance.game_dir,
    )

    client_jar = (
        None
        if _loader_provides_client(resolved.data)
        else DataPaths(app.shared, resolved.base_id).client_jar
    )
    library_files = [
        prepared.paths.libraries / artifact["path"]
        for artifact in prepared.classpath
    ]
    classpath = make_classpath(client_jar, library_files)

    instance.ensure_dirs()

    # Aviso de dependencias de mods faltantes (evita el diálogo de Fabric/Forge).
    try:
        from .modrinth import find_missing_dependencies

        missing_deps = find_missing_dependencies(instance.mods_dir)
        if missing_deps and log:
            log(
                "Aviso: faltan dependencias de mods: "
                + ", ".join(missing_deps)
                + " (instálalas desde Mods)."
            )
    except Exception:  # noqa: BLE001
        pass

    username = instance.username
    player_uuid = offline_uuid(instance.username)
    access_token = "0"
    user_type = "legacy"
    xuid = "0"

    if account and account.get("type") == "microsoft":
        try:
            from .microsoft_auth import MinecraftAccount, ensure_fresh_account
            ms = MinecraftAccount.from_dict(account)
            ms = ensure_fresh_account(ms, log=log)
            username = ms.username or username
            player_uuid = ms.uuid or player_uuid
            access_token = ms.access_token or "0"
            user_type = "msa"
            xuid = ms.xuid or "0"
            # persist refreshed tokens back via callback? handled by caller through returned plan? no
            account["_refreshed"] = ms.to_dict()
        except Exception as exc:
            if log:
                log(f"No se pudo usar la cuenta Microsoft: {exc}. Se usar? modo offline.")
            username = instance.username
            player_uuid = offline_uuid(instance.username)
            access_token = "0"
            user_type = "legacy"
            xuid = "0"

    command, _missing = build_command(
        java=java_executable,
        version=resolved.data,
        version_id=resolved.id,
        paths=prepared.paths,
        game_dir=instance.game_dir,
        username=username,
        player_uuid=player_uuid,
        access_token=access_token,
        memory=instance.memory,
        classpath=classpath,
        assets_root=prepared.assets_root,
        asset_index=prepared.asset_index,
        logging_config=prepared.logging_config,
        features=FEATURES,
        user_type=user_type,
        xuid=xuid,
    )
    return LaunchPlan(command=command, cwd=instance.game_dir)
