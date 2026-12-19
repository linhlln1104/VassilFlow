import asyncio
import json
import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, ValidationError, model_validator

from app.gateway.deps import require_admin_user
from vassilflow.config.env_aliases import env_value
from vassilflow.config.extensions_config import (
    ExtensionsConfig,
    McpRoutingConfig,
    McpToolOverride,
    get_extensions_config,
    normalize_mcp_transport,
    read_extensions_document,
    reload_extensions_config,
    update_extensions_file,
)
from vassilflow.mcp.cache import reset_mcp_tools_cache

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["mcp"])

_ADMIN_REQUIRED_DETAIL = "Admin privileges required to manage MCP configuration."


_MCP_STDIO_COMMAND_ALLOWLIST_ENV = "VASSILFLOW_MCP_STDIO_COMMAND_ALLOWLIST"
_DEFAULT_MCP_STDIO_COMMAND_ALLOWLIST = frozenset({"npx", "uvx"})
# Server names prefix tool names, which model providers limit to these characters.
_SERVER_NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
_SHELL_METACHARS = frozenset(";|&`$<>\n\r")


class McpOAuthConfigResponse(BaseModel):
    """OAuth configuration for an MCP server."""

    enabled: bool = Field(default=True, description="Whether OAuth token injection is enabled")
    token_url: str = Field(default="", description="OAuth token endpoint URL")
    grant_type: Literal["client_credentials", "refresh_token"] = Field(default="client_credentials", description="OAuth grant type")
    client_id: str | None = Field(default=None, description="OAuth client ID")
    client_secret: str | None = Field(default=None, description="OAuth client secret")
    refresh_token: str | None = Field(default=None, description="OAuth refresh token")
    scope: str | None = Field(default=None, description="OAuth scope")
    audience: str | None = Field(default=None, description="OAuth audience")
    token_field: str = Field(default="access_token", description="Token response field containing access token")
    token_type_field: str = Field(default="token_type", description="Token response field containing token type")
    expires_in_field: str = Field(default="expires_in", description="Token response field containing expires-in seconds")
    default_token_type: str = Field(default="Bearer", description="Default token type when response omits token_type")
    refresh_skew_seconds: int = Field(default=60, description="Refresh this many seconds before expiry")
    extra_token_params: dict[str, str] = Field(default_factory=dict, description="Additional form params sent to token endpoint")


class McpServerConfigResponse(BaseModel):
    """Response model for MCP server configuration."""

    enabled: bool = Field(default=True, description="Whether this MCP server is enabled")
    type: str = Field(default="stdio", description="Transport type: 'stdio', 'sse', or 'http'")
    command: str | None = Field(default=None, description="Command to execute to start the MCP server (for stdio type)")
    args: list[str] = Field(default_factory=list, description="Arguments to pass to the command (for stdio type)")
    env: dict[str, str] = Field(default_factory=dict, description="Environment variables for the MCP server")
    url: str | None = Field(default=None, description="URL of the MCP server (for sse or http type)")
    headers: dict[str, str] = Field(default_factory=dict, description="HTTP headers to send (for sse or http type)")
    oauth: McpOAuthConfigResponse | None = Field(default=None, description="OAuth configuration for MCP HTTP/SSE servers")
    description: str = Field(default="", description="Human-readable description of what this MCP server provides")
    routing: McpRoutingConfig = Field(default_factory=McpRoutingConfig, description="Soft routing hints for tools from this MCP server")
    tools: dict[str, McpToolOverride] = Field(default_factory=dict, description="Per-original-tool MCP configuration overrides")
    tool_call_timeout: float | None = Field(default=None, description="Timeout in seconds for individual stdio MCP tool calls")

    @model_validator(mode="before")
    @classmethod
    def _normalize_transport(cls, data: Any) -> Any:
        return normalize_mcp_transport(data)


class McpConfigResponse(BaseModel):
    """Response model for MCP configuration."""

    mcp_servers: dict[str, McpServerConfigResponse] = Field(
        default_factory=dict,
        description="Map of MCP server name to configuration",
    )


class McpConfigUpdateRequest(BaseModel):
    """Request model for updating MCP configuration."""

    mcp_servers: dict[str, McpServerConfigResponse] = Field(
        ...,
        description="Map of MCP server name to configuration",
    )


class McpServerUpdateRequest(BaseModel):
    """Request model for replacing one MCP server."""

    server_name: str = Field(..., description="Name of an existing MCP server")
    server: McpServerConfigResponse = Field(..., description="Complete new configuration")


class McpCacheResetResponse(BaseModel):
    """Response model for resetting the MCP tools cache."""

    success: bool = Field(description="Whether the MCP tools cache was reset")
    message: str = Field(description="Human-readable reset status")


_MASKED_VALUE = "***"


def _allowed_stdio_commands() -> set[str]:
    """Return executable names allowed for API-managed stdio MCP servers."""
    raw = env_value(_MCP_STDIO_COMMAND_ALLOWLIST_ENV)
    base = set(_DEFAULT_MCP_STDIO_COMMAND_ALLOWLIST)
    if raw is None:
        return base
    extra = {item.strip() for item in raw.split(",") if item.strip()}
    return base | extra


def _stdio_command_name(command: str | None, *, server_name: str) -> str:
    """Normalize and validate a stdio command field from the API boundary."""
    if command is None or not command.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MCP server '{server_name}' with stdio transport requires a command.",
        )

    stripped = command.strip()
    has_path_separator = "/" in stripped or "\\" in stripped
    if stripped != command or has_path_separator or any(ch.isspace() for ch in stripped) or any(ch in stripped for ch in _SHELL_METACHARS):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(f"MCP server '{server_name}' command must be a single executable name; put parameters in args instead."),
        )

    return stripped


def _validate_mcp_update_request(request: McpConfigUpdateRequest) -> None:
    """Validate API-submitted MCP config before it is persisted.

    Local config files can still express arbitrary advanced setups, but the
    HTTP API is an untrusted boundary. Restricting stdio commands here reduces
    the blast radius of a compromised authenticated browser session.
    """
    for name, server in request.mcp_servers.items():
        if (server.type or "stdio").lower() == "stdio":
            _validate_stdio_command(name, server.command)


def _validate_stdio_command(name: str, command: str | None) -> None:
    allowed_commands = _allowed_stdio_commands()
    command_name = _stdio_command_name(command, server_name=name)
    if command_name not in allowed_commands:
        allowed = ", ".join(sorted(allowed_commands)) or "<none>"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(f"MCP server '{name}' uses disallowed stdio command '{command_name}'. Allowed commands: {allowed}. Configure {_MCP_STDIO_COMMAND_ALLOWLIST_ENV} to extend this list."),
        )


def _validate_server(name: str, server: McpServerConfigResponse) -> None:
    """Reject a single server the runtime could not connect to.

    A disabled server may keep a command outside the allowlist, so it can still
    be edited; the allowlist applies as soon as it is enabled.
    """
    if server.type == "stdio":
        if server.enabled:
            _validate_stdio_command(name, server.command)
        else:
            _stdio_command_name(server.command, server_name=name)
    elif server.type not in ("sse", "http"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MCP server '{name}' has unsupported type '{server.type}'. Use stdio, sse or http.",
        )
    elif not (server.url or "").startswith(("http://", "https://", "$")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MCP server '{name}' with {server.type} transport requires an http:// or https:// url.",
        )


def _mask_server_config(server: McpServerConfigResponse) -> McpServerConfigResponse:
    """Return a copy of server config with sensitive fields masked.

    Masks env values, header values, and removes OAuth secrets so they
    are not exposed through the GET API endpoint.
    """
    update: dict[str, Any] = {}
    if server.env:
        update["env"] = dict.fromkeys(server.env, _MASKED_VALUE)
    if server.headers:
        update["headers"] = dict.fromkeys(server.headers, _MASKED_VALUE)
    if server.oauth is not None:
        oauth_update: dict[str, Any] = {"client_secret": None, "refresh_token": None}
        if server.oauth.extra_token_params:
            oauth_update["extra_token_params"] = dict.fromkeys(server.oauth.extra_token_params, _MASKED_VALUE)
        update["oauth"] = server.oauth.model_copy(update=oauth_update)
    return server.model_copy(update=update)


def _restore_masked_values(incoming: dict[str, str], existing: dict[str, str], label: str) -> dict[str, str]:
    """Replace ``***`` with the stored value of the same key."""
    restored = {}
    for key, value in incoming.items():
        if value == _MASKED_VALUE:
            if key not in existing:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot set {label} '{key}' to masked value '***'; provide a real value.",
                )
            value = existing[key]
        restored[key] = value
    return restored


def _merge_preserving_secrets(
    incoming: McpServerConfigResponse,
    existing: McpServerConfigResponse,
    *,
    keep_omitted: bool = True,
) -> McpServerConfigResponse:
    """Merge incoming config with existing, preserving secrets masked by GET.

    When the frontend toggles ``enabled`` it round-trips the full config:
    GET (masked) → modify enabled → PUT (masked values sent back).
    This function ensures masked values (``***``) are replaced with the
    real secrets from the current on-disk config.

    ``***`` is only accepted for keys that already exist in *existing*.
    New keys must provide a real value.

    For OAuth secrets, ``None`` means "preserve the existing stored value"
    so masked GET responses can be safely round-tripped. To explicitly clear
    a stored secret, clients may send an empty string, which is converted
    to ``None`` before persisting.

    ``keep_omitted`` carries over routing, per-tool overrides and the timeout
    when *incoming* leaves them out. Pass ``False`` when leaving a field out
    means removing it.
    """
    merged_env = _restore_masked_values(incoming.env, existing.env, "env key")
    merged_headers = _restore_masked_values(incoming.headers, existing.headers, "header")

    merged_oauth = incoming.oauth
    if incoming.oauth is not None and existing.oauth is not None:
        # None = preserve (masked round-trip), "" = explicitly clear, else = new value
        merged_client_secret = existing.oauth.client_secret if incoming.oauth.client_secret is None else (None if incoming.oauth.client_secret == "" else incoming.oauth.client_secret)
        merged_refresh_token = existing.oauth.refresh_token if incoming.oauth.refresh_token is None else (None if incoming.oauth.refresh_token == "" else incoming.oauth.refresh_token)
        merged_oauth = incoming.oauth.model_copy(
            update={
                "client_secret": merged_client_secret,
                "refresh_token": merged_refresh_token,
                "extra_token_params": _restore_masked_values(incoming.oauth.extra_token_params, existing.oauth.extra_token_params, "OAuth parameter"),
            }
        )
    update = {
        "env": merged_env,
        "headers": merged_headers,
        "oauth": merged_oauth,
    }
    if not keep_omitted:
        return incoming.model_copy(update=update)
    if "routing" not in incoming.model_fields_set:
        update["routing"] = existing.routing
    if "tools" not in incoming.model_fields_set:
        update["tools"] = existing.tools
    if "tool_call_timeout" not in incoming.model_fields_set:
        update["tool_call_timeout"] = existing.tool_call_timeout
    return incoming.model_copy(update=update)


def _read_masked_servers() -> dict[str, McpServerConfigResponse]:
    """Return every server as written on disk, with secrets masked.

    Values stay unresolved so that editing a server neither shows nor saves what
    a ``$VAR`` placeholder stands for.
    """
    raw_servers = read_extensions_document().get("mcpServers") or {}
    servers = {}
    for name, resolved in get_extensions_config().mcp_servers.items():
        try:
            server = McpServerConfigResponse(**raw_servers[name])
        except (KeyError, TypeError, ValidationError):
            # For example a placeholder in a numeric field.
            server = McpServerConfigResponse(**resolved.model_dump(exclude_unset=True))
        # Always sent, even when the file leaves them to their defaults.
        server.enabled = resolved.enabled
        server.description = server.description or ""
        servers[name] = _mask_server_config(server)
    return servers


def _server_document(server: McpServerConfigResponse, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build the JSON stored for one server, keeping stored keys this API does not model."""
    known = {*McpServerConfigResponse.model_fields, "transport"}
    document = {key: value for key, value in (previous or {}).items() if key not in known}
    # Unset fields stay out: for a tool override, writing a default is not the
    # same as inheriting the server's value.
    document.update(server.model_dump(mode="json", exclude_unset=True))
    document.update(enabled=server.enabled, type=server.type)
    for key in ("env", "headers", "oauth", "description"):
        if not document.get(key):
            document.pop(key, None)
    return document


async def _change_servers(change: Callable[[dict[str, Any]], None]) -> McpConfigResponse:
    """Apply *change* to the stored servers, then reload configuration and tools."""

    def mutate(document: dict[str, Any]) -> None:
        servers = document.setdefault("mcpServers", {})
        if not isinstance(servers, dict):
            raise ValueError("'mcpServers' in the extensions config must be an object")
        change(servers)

    def apply() -> dict[str, McpServerConfigResponse]:
        update_extensions_file(mutate)
        return _read_masked_servers()

    try:
        servers = await asyncio.to_thread(apply)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except OSError as e:
        logger.error("Failed to save MCP configuration: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to save MCP configuration.") from e
    reset_mcp_tools_cache()
    return McpConfigResponse(mcp_servers=servers)


def _server_not_found(name: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"MCP server '{name}' not found.")


@router.get(
    "/mcp/config",
    response_model=McpConfigResponse,
    response_model_exclude_unset=True,
    summary="Get MCP Configuration",
    description="Retrieve the current Model Context Protocol (MCP) server configurations.",
)
async def get_mcp_configuration(request: Request) -> McpConfigResponse:
    """Get the current MCP configuration.

    Returns:
        The current MCP configuration with all servers.

    Example:
        ```json
        {
            "mcp_servers": {
                "github": {
                    "enabled": true,
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-github"],
                    "env": {"GITHUB_TOKEN": "***"},
                    "description": "GitHub MCP server for repository operations"
                }
            }
        }
        ```
    """
    await require_admin_user(request, detail=_ADMIN_REQUIRED_DETAIL)

    return McpConfigResponse(mcp_servers=await asyncio.to_thread(_read_masked_servers))


@router.post(
    "/mcp/config/servers",
    response_model=McpConfigResponse,
    response_model_exclude_unset=True,
    status_code=201,
    summary="Add MCP Servers",
    description="Add one or more MCP servers without touching existing ones.",
)
async def add_mcp_servers(request: Request, body: McpConfigUpdateRequest) -> McpConfigResponse:
    """Add servers; an existing name is rejected with 409."""
    await require_admin_user(request, detail=_ADMIN_REQUIRED_DETAIL)
    if not body.mcp_servers:
        raise HTTPException(status_code=400, detail="Provide at least one MCP server.")
    added = {}
    for name, server in body.mcp_servers.items():
        if not _SERVER_NAME_PATTERN.fullmatch(name):
            raise HTTPException(
                status_code=400,
                detail=f"MCP server name '{name}' is not valid. Use up to 64 letters, digits, hyphens or underscores.",
            )
        _validate_server(name, server)
        added[name] = _server_document(_merge_preserving_secrets(server, McpServerConfigResponse(oauth=McpOAuthConfigResponse()), keep_omitted=False))

    def change(servers: dict[str, Any]) -> None:
        for name in added:
            if name in servers:
                raise HTTPException(status_code=409, detail=f"MCP server '{name}' already exists.")
        servers.update(added)

    return await _change_servers(change)


@router.put(
    "/mcp/config/server",
    response_model=McpConfigResponse,
    response_model_exclude_unset=True,
    summary="Replace One MCP Server",
    description="Replace one MCP server. Fields left out are removed; masked values keep the stored secret.",
)
async def replace_mcp_server(request: Request, body: McpServerUpdateRequest) -> McpConfigResponse:
    """Replace one server and leave the others as they are."""
    await require_admin_user(request, detail=_ADMIN_REQUIRED_DETAIL)
    name = body.server_name
    _validate_server(name, body.server)

    def change(servers: dict[str, Any]) -> None:
        if name not in servers:
            raise _server_not_found(name)
        stored = servers[name]
        merged = _merge_preserving_secrets(body.server, McpServerConfigResponse(**stored), keep_omitted=False)
        servers[name] = _server_document(merged, stored)

    return await _change_servers(change)


@router.delete(
    "/mcp/config/servers/{server_name:path}",
    response_model=McpConfigResponse,
    response_model_exclude_unset=True,
    summary="Delete One MCP Server",
    description="Delete one MCP server without touching the others.",
)
async def delete_mcp_server(request: Request, server_name: str) -> McpConfigResponse:
    """Delete one server by name."""
    await require_admin_user(request, detail=_ADMIN_REQUIRED_DETAIL)

    def change(servers: dict[str, Any]) -> None:
        if server_name not in servers:
            raise _server_not_found(server_name)
        del servers[server_name]

    return await _change_servers(change)


@router.post(
    "/mcp/cache/reset",
    response_model=McpCacheResetResponse,
    summary="Reset MCP Tools Cache",
    description=("Reset cached MCP tools and pooled sessions process-wide so tools are reloaded on next use. This affects all threads and users in the current Gateway process."),
)
async def reset_mcp_tools_cache_endpoint(request: Request) -> McpCacheResetResponse:
    """Reset cached MCP tools and persistent sessions process-wide.

    The next agent run or tool lookup will reload tools from the configured MCP
    servers. This affects all threads and users in the current Gateway process,
    and avoids relying on extensions_config.json mtime changes.
    """
    await require_admin_user(request, detail=_ADMIN_REQUIRED_DETAIL)
    reset_mcp_tools_cache()
    return McpCacheResetResponse(
        success=True,
        message="MCP tools cache reset. Tools will reload on next use.",
    )


@router.put(
    "/mcp/config",
    response_model=McpConfigResponse,
    summary="Update MCP Configuration",
    description="Update Model Context Protocol (MCP) server configurations and save to file.",
)
async def update_mcp_configuration(request: Request, body: McpConfigUpdateRequest) -> McpConfigResponse:
    """Update the MCP configuration.

    This will:
    1. Save the new configuration to the mcp_config.json file
    2. Reload the configuration cache
    3. Reset MCP tools cache to trigger reinitialization

    Args:
        request: The new MCP configuration to save.

    Returns:
        The updated MCP configuration.

    Raises:
        HTTPException: 500 if the configuration file cannot be written.

    Example Request:
        ```json
        {
            "mcp_servers": {
                "github": {
                    "enabled": true,
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-github"],
                    "env": {"GITHUB_TOKEN": "$GITHUB_TOKEN"},
                    "description": "GitHub MCP server for repository operations"
                }
            }
        }
        ```
    """
    try:
        await require_admin_user(request, detail=_ADMIN_REQUIRED_DETAIL)
        _validate_mcp_update_request(body)

        # Get the current config path (or determine where to save it)
        config_path = ExtensionsConfig.resolve_config_path()

        # If no config file exists, create one in the parent directory (project root)
        if config_path is None:
            config_path = Path.cwd().parent / "extensions_config.json"
            logger.info(f"No existing extensions config found. Creating new config at: {config_path}")

        # Load current config to preserve skills
        current_config = get_extensions_config()

        # Load raw (un-resolved) JSON from disk to use as the merge source.
        # This preserves $VAR placeholders in env values and top-level keys
        # like mcpInterceptors that would otherwise be lost.
        raw_servers: dict[str, dict] = {}
        raw_other_keys: dict = {}
        if config_path is not None and config_path.exists():
            with open(config_path, encoding="utf-8") as f:
                raw_data = json.load(f)
            raw_servers = raw_data.get("mcpServers", {})
            # Preserve any top-level keys beyond mcpServers/skills
            for key, value in raw_data.items():
                if key not in ("mcpServers", "skills"):
                    raw_other_keys[key] = value

        # Merge incoming server configs with raw on-disk secrets
        merged_servers: dict[str, McpServerConfigResponse] = {}
        for name, incoming in body.mcp_servers.items():
            raw_server = raw_servers.get(name)
            if raw_server is not None:
                merged_servers[name] = _merge_preserving_secrets(
                    incoming,
                    McpServerConfigResponse(**raw_server),
                )
            else:
                merged_servers[name] = incoming

        # Build config data preserving all top-level keys from the original file
        config_data = dict(raw_other_keys)
        config_data["mcpServers"] = {name: _server_document(server, raw_servers.get(name)) for name, server in merged_servers.items()}
        config_data["skills"] = {name: {"enabled": skill.enabled} for name, skill in current_config.skills.items()}

        # Write the configuration to file
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config_data, f, indent=2)

        logger.info(f"MCP configuration updated and saved to: {config_path}")

        # Reload the Gateway configuration and update the global cache. The
        # agent runtime lives in Gateway, so this keeps API reads and tool
        # execution aligned after extensions_config.json changes.
        reloaded_config = reload_extensions_config()
        reset_mcp_tools_cache()
        servers = {name: _mask_server_config(McpServerConfigResponse(**server.model_dump())) for name, server in reloaded_config.mcp_servers.items()}
        return McpConfigResponse(mcp_servers=servers)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update MCP configuration: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update MCP configuration: {str(e)}")
