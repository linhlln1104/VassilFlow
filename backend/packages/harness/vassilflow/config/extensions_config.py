"""Unified extensions configuration for MCP servers and skills."""

import json
import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from vassilflow.config.env_aliases import env_value
from vassilflow.config.runtime_paths import existing_project_file, project_root

logger = logging.getLogger(__name__)

_extensions_file_lock = threading.Lock()

_MAX_MCP_ROUTING_KEYWORDS = 16
_MAX_MCP_ROUTING_KEYWORD_LENGTH = 80
_MCP_ROUTING_PROMPT_DELIMITERS = frozenset("`<>")


class McpRoutingConfig(BaseModel):
    """Soft model-routing hints for MCP tools."""

    mode: Literal["off", "prefer"] = Field(
        default="off",
        description="Whether matching requests should prefer this MCP tool.",
    )
    priority: int = Field(
        default=0,
        description="Hint ordering key; higher values are rendered first.",
    )
    keywords: list[str] = Field(
        default_factory=list,
        max_length=_MAX_MCP_ROUTING_KEYWORDS,
        description="Operator-authored terms describing requests that match this tool.",
    )
    model_config = ConfigDict(extra="forbid")

    @field_validator("priority")
    @classmethod
    def _clamp_priority(cls, value: int) -> int:
        if value < 0:
            logger.warning("MCP routing priority %s is below 0; clamping to 0.", value)
            return 0
        if value > 100:
            logger.warning("MCP routing priority %s is above 100; clamping to 100.", value)
            return 100
        return value

    @field_validator("keywords")
    @classmethod
    def _validate_keywords(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for value in values:
            keyword = value.strip()
            if not keyword:
                continue
            if len(keyword) > _MAX_MCP_ROUTING_KEYWORD_LENGTH:
                raise ValueError(f"MCP routing keywords must be at most {_MAX_MCP_ROUTING_KEYWORD_LENGTH} characters")
            if any(ord(char) < 32 or ord(char) == 127 for char in keyword) or any(char in keyword for char in _MCP_ROUTING_PROMPT_DELIMITERS):
                raise ValueError("MCP routing keywords cannot contain control characters or prompt delimiters")
            if keyword not in normalized:
                normalized.append(keyword)
        return normalized


class McpToolOverride(BaseModel):
    """Supported per-tool MCP configuration overrides."""

    routing: McpRoutingConfig = Field(default_factory=McpRoutingConfig)
    model_config = ConfigDict(extra="forbid")


def _skill_config_key(name: str, category: str) -> str:
    return f"{category}:{name}"


class McpOAuthConfig(BaseModel):
    """OAuth configuration for an MCP server (HTTP/SSE transports)."""

    enabled: bool = Field(default=True, description="Whether OAuth token injection is enabled")
    token_url: str = Field(description="OAuth token endpoint URL")
    grant_type: Literal["client_credentials", "refresh_token"] = Field(
        default="client_credentials",
        description="OAuth grant type",
    )
    client_id: str | None = Field(default=None, description="OAuth client ID")
    client_secret: str | None = Field(default=None, description="OAuth client secret")
    refresh_token: str | None = Field(default=None, description="OAuth refresh token (for refresh_token grant)")
    scope: str | None = Field(default=None, description="OAuth scope")
    audience: str | None = Field(default=None, description="OAuth audience (provider-specific)")
    token_field: str = Field(default="access_token", description="Field name containing access token in token response")
    token_type_field: str = Field(default="token_type", description="Field name containing token type in token response")
    expires_in_field: str = Field(default="expires_in", description="Field name containing expiry (seconds) in token response")
    default_token_type: str = Field(default="Bearer", description="Default token type when missing in token response")
    refresh_skew_seconds: int = Field(default=60, description="Refresh token this many seconds before expiry")
    extra_token_params: dict[str, str] = Field(default_factory=dict, description="Additional form params sent to token endpoint")
    model_config = ConfigDict(extra="allow")


class McpServerConfig(BaseModel):
    """Configuration for a single MCP server."""

    enabled: bool = Field(default=True, description="Whether this MCP server is enabled")
    type: str = Field(default="stdio", description="Transport type: 'stdio', 'sse', or 'http'")
    command: str | None = Field(default=None, description="Command to execute to start the MCP server (for stdio type)")
    args: list[str] = Field(default_factory=list, description="Arguments to pass to the command (for stdio type)")
    env: dict[str, str] = Field(default_factory=dict, description="Environment variables for the MCP server")
    url: str | None = Field(default=None, description="URL of the MCP server (for sse or http type)")
    headers: dict[str, str] = Field(default_factory=dict, description="HTTP headers to send (for sse or http type)")
    oauth: McpOAuthConfig | None = Field(default=None, description="OAuth configuration (for sse or http type)")
    description: str = Field(default="", description="Human-readable description of what this MCP server provides")
    routing: McpRoutingConfig = Field(default_factory=McpRoutingConfig, description="Soft routing hints for tools from this MCP server")
    tools: dict[str, McpToolOverride] = Field(default_factory=dict, description="Per-original-tool MCP configuration overrides")
    tool_call_timeout: float | None = Field(
        default=None,
        description="Timeout in seconds for individual stdio MCP tool calls. HTTP/SSE servers use transport-level timeouts. None means no timeout.",
    )
    model_config = ConfigDict(extra="allow")

    @model_validator(mode="before")
    @classmethod
    def _accept_transport_alias(cls, data: Any) -> Any:
        """Accept the MCP-spec ``transport`` field as an alias for ``type``.

        The official MCP configuration schema uses ``transport`` to indicate
        the transport mechanism (``stdio``/``sse``/``http``). Earlier versions
        of this project only honored ``type``, which caused remote SSE/HTTP
        servers configured with just ``transport`` to be incorrectly treated as
        ``stdio`` (the default). This validator normalizes the two so either
        spelling works, with ``type`` taking precedence when both are provided.
        """
        return normalize_mcp_transport(data)


def normalize_mcp_transport(data: Any) -> Any:
    """Fill in ``type`` for the spellings MCP servers publish in their READMEs.

    Accepts ``transport`` instead of ``type``, the ``streamable-http`` names for
    ``http``, and a bare ``url`` without either.
    """
    if not isinstance(data, dict):
        return data
    transport = data.get("type") or data.get("transport")
    if not transport and data.get("url") and not data.get("command"):
        transport = "http"
    if isinstance(transport, str) and transport.lower().replace("_", "-") in {"streamable-http", "streamablehttp"}:
        transport = "http"
    if transport and transport != data.get("type"):
        return {**data, "type": transport}
    return data


def resolve_effective_mcp_routing(server_config: McpServerConfig | None, original_tool_name: str) -> dict[str, Any]:
    """Merge server routing with explicitly configured fields for one tool."""
    if server_config is None:
        return McpRoutingConfig().model_dump(mode="json")

    effective = server_config.routing.model_dump(mode="json")
    override = server_config.tools.get(original_tool_name)
    if override is not None and "routing" in override.model_fields_set:
        effective.update(override.routing.model_dump(mode="json", exclude_unset=True))
    return effective


class SkillStateConfig(BaseModel):
    """Configuration for a single skill's state."""

    enabled: bool = Field(default=True, description="Whether this skill is enabled")


class ExtensionsConfig(BaseModel):
    """Unified configuration for MCP servers and skills."""

    mcp_servers: dict[str, McpServerConfig] = Field(
        default_factory=dict,
        description="Map of MCP server name to configuration",
        alias="mcpServers",
    )
    skills: dict[str, SkillStateConfig] = Field(
        default_factory=dict,
        description="Map of skill id (`category:name`) to state configuration",
    )
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    @classmethod
    def resolve_config_path(cls, config_path: str | None = None) -> Path | None:
        """Resolve the extensions config file path.

        Priority:
        1. If provided `config_path` argument, use it.
        2. If provided `VASSILFLOW_EXTENSIONS_CONFIG_PATH` environment variable, use it.
        3. Otherwise, search the caller project root for `extensions_config.json`, then `mcp_config.json`.
        4. For backward compatibility, also search legacy backend/repository-root defaults.
        5. If not found, return None (extensions are optional).

        Args:
            config_path: Optional path to extensions config file.

        Resolution order:
            1. If provided `config_path` argument, use it.
            2. If provided `VASSILFLOW_EXTENSIONS_CONFIG_PATH` environment variable, use it.
            3. Otherwise, search the caller project root for
               `extensions_config.json`, then legacy `mcp_config.json`.
            4. Finally, search backend/repository-root defaults for monorepo compatibility.

        Returns:
            Path to the extensions config file if found, otherwise None.
        """
        if config_path:
            path = Path(config_path)
            if not path.exists():
                raise FileNotFoundError(f"Extensions config file specified by param `config_path` not found at {path}")
            return path
        elif env_config_path := env_value("VASSILFLOW_EXTENSIONS_CONFIG_PATH"):
            path = Path(env_config_path)
            if not path.exists():
                raise FileNotFoundError(f"Extensions config file specified by environment variable `VASSILFLOW_EXTENSIONS_CONFIG_PATH` not found at {path}")
            return path
        else:
            project_config = existing_project_file(("extensions_config.json", "mcp_config.json"))
            if project_config is not None:
                return project_config

            backend_dir = Path(__file__).resolve().parents[4]
            repo_root = backend_dir.parent
            for path in (
                backend_dir / "extensions_config.json",
                repo_root / "extensions_config.json",
                backend_dir / "mcp_config.json",
                repo_root / "mcp_config.json",
            ):
                if path.exists():
                    return path

            # Extensions are optional, so return None if not found
            return None

    @classmethod
    def from_file(cls, config_path: str | None = None) -> "ExtensionsConfig":
        """Load extensions config from JSON file.

        See `resolve_config_path` for more details.

        Args:
            config_path: Path to the extensions config file.

        Returns:
            ExtensionsConfig: The loaded config, or empty config if file not found.
        """
        resolved_path = cls.resolve_config_path(config_path)
        if resolved_path is None:
            # Return empty config if extensions config file is not found
            return cls(mcp_servers={}, skills={})

        try:
            with open(resolved_path, encoding="utf-8") as f:
                config_data = json.load(f)
            config_data = cls.resolve_env_variables(config_data)
            return cls.model_validate(config_data)
        except json.JSONDecodeError as e:
            raise ValueError(f"Extensions config file at {resolved_path} is not valid JSON: {e}") from e
        except Exception as e:
            raise RuntimeError(f"Failed to load extensions config from {resolved_path}: {e}") from e

    @classmethod
    def resolve_env_variables(cls, config: Any) -> Any:
        """Recursively resolve VassilFlow environment variables in the config.

        Environment variables are resolved from the process environment.

        Args:
            config: The config to resolve environment variables in.

        Returns:
            The config with environment variables resolved.
        """
        if isinstance(config, str):
            if not config.startswith("$"):
                return config
            resolved_env_value = env_value(config[1:])
            if resolved_env_value is None:
                # Unresolved placeholder — store empty string so downstream
                # consumers (e.g. MCP servers) don't receive the literal "$VAR"
                # token as an actual environment value.
                return ""
            return resolved_env_value

        if isinstance(config, dict):
            resolved: dict[Any, Any] = {}
            for key, value in config.items():
                if key == "routing" and isinstance(value, dict):
                    resolved[key] = {routing_key: routing_value if routing_key == "keywords" else cls.resolve_env_variables(routing_value) for routing_key, routing_value in value.items()}
                else:
                    resolved[key] = cls.resolve_env_variables(value)
            return resolved

        if isinstance(config, list):
            return [cls.resolve_env_variables(item) for item in config]

        if isinstance(config, tuple):
            return tuple(cls.resolve_env_variables(item) for item in config)

        return config

    def get_enabled_mcp_servers(self) -> dict[str, McpServerConfig]:
        """Get only the enabled MCP servers.

        Returns:
            Dictionary of enabled MCP servers.
        """
        return {name: config for name, config in self.mcp_servers.items() if config.enabled}

    def is_skill_enabled(self, skill_name: str, skill_category: str) -> bool:
        """Check if a skill is enabled.

        Args:
            skill_name: Name of the skill
            skill_category: Category of the skill

        Returns:
            True if enabled, False otherwise
        """
        skill_config = self.skills.get(_skill_config_key(skill_name, skill_category))
        if skill_config is None:
            # Default to enable for public & custom skill
            return skill_category in ("public", "custom")
        return skill_config.enabled


_extensions_config: ExtensionsConfig | None = None


def get_extensions_config() -> ExtensionsConfig:
    """Get the extensions config instance.

    Returns a cached singleton instance. Use `reload_extensions_config()` to reload
    from file, or `reset_extensions_config()` to clear the cache.

    Returns:
        The cached ExtensionsConfig instance.
    """
    global _extensions_config
    if _extensions_config is None:
        _extensions_config = ExtensionsConfig.from_file()
    return _extensions_config


def reload_extensions_config(config_path: str | None = None) -> ExtensionsConfig:
    """Reload the extensions config from file and update the cached instance.

    This is useful when the config file has been modified and you want
    to pick up the changes without restarting the application.

    Args:
        config_path: Optional path to extensions config file. If not provided,
                     uses the default resolution strategy.

    Returns:
        The newly loaded ExtensionsConfig instance.
    """
    global _extensions_config
    _extensions_config = ExtensionsConfig.from_file(config_path)
    return _extensions_config


def update_extensions_file(mutate: Callable[[dict[str, Any]], None]) -> ExtensionsConfig:
    """Change the extensions file in place and reload it.

    ``mutate`` receives the document as written on disk, so ``$VAR``
    placeholders and unrelated keys survive. Nothing is written when the result
    would not load. Does blocking IO; call it from a worker thread.
    """
    with _extensions_file_lock:
        config_path = ExtensionsConfig.resolve_config_path()
        if config_path is None:
            config_path = project_root() / "extensions_config.json"
            logger.info("No existing extensions config found. Creating new config at: %s", config_path)
        document = read_extensions_document(config_path)
        mutate(document)
        try:
            ExtensionsConfig.model_validate(ExtensionsConfig.resolve_env_variables(document))
        except ValidationError as e:
            raise ValueError(f"Invalid extensions config: {e}") from e
        payload = json.dumps(document, indent=2, ensure_ascii=False)
        # Written in place: in Docker the file is a bind mount, which cannot be
        # replaced by renaming another file over it.
        config_path.write_text(payload + "\n", encoding="utf-8")
        return reload_extensions_config(str(config_path))


def read_extensions_document(config_path: Path | None = None) -> dict[str, Any]:
    """Return the extensions file without resolving ``$VAR`` placeholders."""
    config_path = config_path or ExtensionsConfig.resolve_config_path()
    if config_path is None or not config_path.exists():
        return {}
    try:
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"Extensions config file at {config_path} is not valid JSON: {e}") from e
    if not isinstance(document, dict):
        raise ValueError(f"Extensions config file at {config_path} must contain a JSON object")
    return document


def reset_extensions_config() -> None:
    """Reset the cached extensions config instance.

    This clears the singleton cache, causing the next call to
    `get_extensions_config()` to reload from file. Useful for testing
    or when switching between different configurations.
    """
    global _extensions_config
    _extensions_config = None


def set_extensions_config(config: ExtensionsConfig) -> None:
    """Set a custom extensions config instance.

    This allows injecting a custom or mock config for testing purposes.

    Args:
        config: The ExtensionsConfig instance to use.
    """
    global _extensions_config
    _extensions_config = config
