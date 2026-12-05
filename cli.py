#!/usr/bin/env python3
"""CLI de TimeBlock Launcher: gestiona instancias, loaders y lanzamiento."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from mc.instance import Instance
from mc.manifest import load_manifest
from mc.runner import prepare_launch
from mc.storage import AppPaths, default_root
from mc.version import (
    fabric_loader_versions,
    forge_versions,
    install_loader,
    latest_loader,
    neoforge_versions,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="timeblock",
        description="Launcher de Minecraft Java con instancias, Fabric, Forge y NeoForge.",
    )
    parser.add_argument(
        "--data",
        default=None,
        help="Carpeta de datos (por defecto %%APPDATA%%\\TimeBlockLauncher)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    listing = sub.add_parser("instances", help="Listar instancias")
    listing.set_defaults(func=cmd_instances)

    create = sub.add_parser("create", help="Crear e instalar una instancia")
    create.add_argument("name")
    create.add_argument("--mc", required=True, help="Versión de Minecraft, ej. 26.3")
    create.add_argument(
        "--loader", choices=["vanilla", "fabric", "forge", "neoforge"], default="vanilla"
    )
    create.add_argument("--loader-version", default=None)
    create.add_argument("--username", default=os.environ.get("USERNAME") or "Steve")
    create.add_argument("--memory", default="2G")
    create.add_argument("--java", default=None)
    create.add_argument(
        "--no-assets", action="store_true", help="No descargar assets todavía"
    )
    create.set_defaults(func=cmd_create)

    install = sub.add_parser("install", help="Reinstalar/verificar una instancia")
    install.add_argument("name")
    install.add_argument("--no-assets", action="store_true")
    install.set_defaults(func=cmd_install)

    launch = sub.add_parser("launch", help="Lanzar una instancia")
    launch.add_argument("name")
    launch.add_argument("--java", default=None)
    launch.add_argument("--dry-run", action="store_true")
    launch.add_argument(
        "--verify-assets",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Garantizar/verificar los assets al lanzar (por defecto: sí)",
    )
    launch.set_defaults(func=cmd_launch)

    delete = sub.add_parser("delete", help="Borrar una instancia y sus archivos")
    delete.add_argument("name")
    delete.add_argument("--yes", action="store_true")
    delete.set_defaults(func=cmd_delete)

    versions = sub.add_parser("versions", help="Listar versiones de Minecraft")
    versions.add_argument("--limit", type=int, default=20)
    versions.set_defaults(func=cmd_versions)

    fabric = sub.add_parser("fabric-versions", help="Listar versiones de Fabric")
    fabric.add_argument("--mc", required=True)
    fabric.add_argument("--limit", type=int, default=10)
    fabric.set_defaults(func=cmd_fabric_versions)

    forge = sub.add_parser("forge-versions", help="Listar versiones de Forge")
    forge.add_argument("--mc", required=True)
    forge.add_argument("--limit", type=int, default=10)
    forge.set_defaults(func=cmd_forge_versions)

    neoforge = sub.add_parser(
        "neoforge-versions", help="Listar versiones de NeoForge"
    )
    neoforge.add_argument("--mc", required=True)
    neoforge.add_argument("--limit", type=int, default=10)
    neoforge.set_defaults(func=cmd_neoforge_versions)

    return parser


def find_instance(app: AppPaths, name: str) -> Instance:
    for instance in Instance.list_all(app.instances):
        if instance.id == name or instance.name.lower() == name.lower():
            return instance
    raise SystemExit(f"No existe la instancia: {name}")


def loader_text(instance: Instance) -> str:
    names = {"forge": "Forge", "neoforge": "NeoForge", "fabric": "Fabric"}
    if instance.loader == "vanilla":
        return "Vanilla"
    name = names.get(instance.loader, instance.loader.title())
    return f"{name} {instance.loader_version}"


def cmd_instances(app: AppPaths, _args) -> int:
    instances = Instance.list_all(app.instances)
    if not instances:
        print("No hay instancias. Crea una con: cli.py create <nombre> --mc <versión>")
        return 0

    for instance in instances:
        print(
            f"{instance.id:<24} {instance.name:<26} "
            f"MC {instance.mc_version:<10} {loader_text(instance):<22} {instance.username}"
        )
    return 0


def cmd_create(app: AppPaths, args) -> int:
    loader_version = args.loader_version
    if args.loader != "vanilla" and not loader_version:
        loader_version = latest_loader(args.loader, args.mc)
        if not loader_version:
            print(
                f"{args.loader} no tiene versiones para {args.mc}",
                file=sys.stderr,
            )
            return 1

    instance = Instance.create(
        app.instances,
        name=args.name,
        mc_version=args.mc,
        loader=args.loader,
        loader_version=loader_version,
        username=args.username,
        memory=args.memory,
        java=args.java,
    )
    print(f"Instancia creada: {instance.id} ({instance.name})")

    try:
        install_loader(
            app,
            instance.mc_version,
            instance.loader,
            instance.loader_version,
            with_assets=not args.no_assets,
            log=print,
            java=instance.java,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Error instalando: {exc}", file=sys.stderr)
        print(f"Puedes reintentar con: cli.py install {instance.id}")
        return 1

    print(f"\nListo. Lanza con: cli.py launch {instance.id}")
    return 0


def cmd_install(app: AppPaths, args) -> int:
    instance = find_instance(app, args.name)
    try:
        install_loader(
            app,
            instance.mc_version,
            instance.loader,
            instance.loader_version,
            with_assets=not args.no_assets,
            log=print,
            java=instance.java,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Error instalando: {exc}", file=sys.stderr)
        return 1
    print("Instalación completada.")
    return 0


def cmd_launch(app: AppPaths, args) -> int:
    instance = find_instance(app, args.name)
    try:
        plan = prepare_launch(
            app,
            instance,
            java=args.java,
            verify_assets=args.verify_assets,
            log=print,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"No se pudo preparar el lanzamiento: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print("\nComando:")
        if os.name == "nt":
            print("  " + subprocess.list2cmdline(plan.command))
        else:
            print("  " + " ".join(plan.command))
        return 0

    print(f"\nLanzando {instance.name} ({instance.mc_version})...")
    instance.mark_played()
    return subprocess.Popen(plan.command, cwd=str(plan.cwd)).wait()


def cmd_delete(app: AppPaths, args) -> int:
    instance = find_instance(app, args.name)
    if not args.yes:
        answer = input(f"¿Borrar '{instance.name}' y todos sus archivos? [s/N] ")
        if answer.strip().lower() not in ("s", "si", "sí", "y", "yes"):
            print("Cancelado.")
            return 0
    instance.delete()
    print(f"Instancia borrada: {instance.id}")
    return 0


def cmd_versions(app: AppPaths, args) -> int:
    manifest, from_cache = load_manifest(app.root)
    if from_cache:
        print("(usando manifiesto en caché)")
    latest = manifest["latest"]
    print(f"Última release: {latest['release']} | snapshot: {latest['snapshot']}")
    for entry in manifest["versions"][: args.limit]:
        print(
            f"  {entry['id']:<22} {entry.get('type', '?'):<10} "
            f"{entry.get('releaseTime', '')}"
        )
    return 0


def cmd_fabric_versions(_app: AppPaths, args) -> int:
    loaders = fabric_loader_versions(args.mc)
    if not loaders:
        print(f"Fabric no tiene versiones para {args.mc}")
        return 0
    for loader in loaders[: args.limit]:
        stable = "estable" if loader.get("stable") else "inestable"
        print(f"  {loader.get('version', '?'):<14} {stable}")
    return 0


def cmd_forge_versions(_app: AppPaths, args) -> int:
    versions = forge_versions(args.mc)
    if not versions:
        print(f"Forge no tiene versiones para {args.mc}")
        return 0
    for item in versions[: args.limit]:
        stable = "recomendada" if item["stable"] else ""
        print(f"  {item['version']:<16} {stable}")
    return 0


def cmd_neoforge_versions(_app: AppPaths, args) -> int:
    versions = neoforge_versions(args.mc)
    if not versions:
        print(f"NeoForge no tiene versiones para {args.mc}")
        return 0
    for item in versions[: args.limit]:
        stable = "estable" if item["stable"] else "beta"
        print(f"  {item['version']:<18} {stable}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    root = Path(args.data).expanduser().resolve() if args.data else default_root()
    app = AppPaths(root).ensure()
    return args.func(app, args)


if __name__ == "__main__":
    raise SystemExit(main())
