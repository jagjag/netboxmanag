"""CLI entry point for netboxmanager."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

from .config import Settings
from .sync import SyncEngine

console = Console()


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


def print_settings(settings: Settings) -> None:
    table = Table(title="Configuration", show_header=False)
    table.add_column("Key", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("SmartX URL", str(settings.smartx_url))
    table.add_row("SmartX Username", settings.smartx_username)
    table.add_row("NetBox URL", str(settings.netbox_url))
    table.add_row("NetBox Verify SSL", str(settings.netbox_verify_ssl))
    table.add_row("Dry Run", str(settings.dry_run))
    table.add_row("Cleanup", str(settings.cleanup))
    console.print(table)


@click.group()
@click.option("--config", "config_file", type=click.Path(exists=True), help="Path to .env config file")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
@click.pass_context
def cli(ctx: click.Context, config_file: str | None, verbose: bool) -> None:
    """NetboxManager - Sync SmartX VMs and clusters to NetBox."""
    setup_logging(verbose)
    # Load settings; if config_file provided, pydantic will read it via env_file
    kwargs: dict = {}
    if config_file:
        kwargs["_env_file"] = config_file
    try:
        settings = Settings(**kwargs)
    except Exception as exc:
        console.print(f"[red]Failed to load configuration: {exc}[/red]")
        sys.exit(1)
    ctx.ensure_object(dict)
    ctx.obj["settings"] = settings


@cli.command()
@click.option("--dry-run", is_flag=True, help="Preview changes without applying")
@click.option("--cleanup", is_flag=True, help="Delete orphaned NetBox objects")
@click.pass_context
def sync(ctx: click.Context, dry_run: bool, cleanup: bool) -> None:
    """Run synchronization from SmartX to NetBox."""
    settings: Settings = ctx.obj["settings"]
    try:
        settings.validate()
    except Exception as exc:
        console.print(f"[red]Configuration error: {exc}[/red]")
        sys.exit(1)

    if dry_run:
        settings.dry_run = True
    if cleanup:
        settings.cleanup = True

    print_settings(settings)

    try:
        with SyncEngine(settings) as engine:
            engine.run()
    except Exception as exc:
        console.print(f"[red]Sync failed: {exc}[/red]")
        logging.getLogger(__name__).exception("Sync failed")
        sys.exit(1)

    console.print("[green]Sync completed successfully[/green]")


@cli.command()
@click.pass_context
def validate_config(ctx: click.Context) -> None:
    """Validate configuration and test API connectivity."""
    settings: Settings = ctx.obj["settings"]
    try:
        settings.validate()
    except Exception as exc:
        console.print(f"[red]Configuration error: {exc}[/red]")
        sys.exit(1)
    print_settings(settings)

    ok = True

    # Test SmartX login
    from .smartx_client import SmartxClient, SmartxError

    try:
        with SmartxClient(
            base_url=settings.smartx_base_url(),
            username=settings.smartx_username,
            password=settings.smartx_password,
        ) as client:
            client.login()
            console.print("[green]SmartX connection OK[/green]")
    except SmartxError as exc:
        console.print(f"[red]SmartX connection failed: {exc}[/red]")
        ok = False

    # Test NetBox connection
    from .netbox_client import NetBoxClient, NetBoxError

    try:
        with NetBoxClient(
            base_url=settings.netbox_base_url(),
            token=settings.netbox_token,
            verify_ssl=settings.netbox_verify_ssl,
        ) as client:
            # Lightweight call to verify auth
            client._request("GET", "/api/")
            console.print("[green]NetBox connection OK[/green]")
    except NetBoxError as exc:
        console.print(f"[red]NetBox connection failed: {exc}[/red]")
        ok = False

    if ok:
        console.print("[bold green]All connectivity checks passed[/bold green]")
    else:
        raise click.Exit(1)


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
