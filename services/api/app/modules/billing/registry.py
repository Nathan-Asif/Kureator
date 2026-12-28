from dataclasses import dataclass
from typing import Any, Literal

from app.core.errors import ApiError

EntitlementValueType = Literal["limit", "boolean", "string", "json"]
QuotaResetPeriod = Literal["monthly", "lifetime", "none"]


@dataclass(frozen=True)
class FeatureDefinition:
    """Centralized definition for a metered quota, boolean permission, or capability."""

    key: str
    name: str
    description: str
    value_type: EntitlementValueType
    unit: str | None = None
    reset_period: QuotaResetPeriod = "none"
    default_limit: int | None = None
    default_is_unlimited: bool = False
    default_bool: bool | None = None
    default_config: dict[str, Any] | None = None
    is_future_capability: bool = False


_FEATURE_DEFINITIONS: tuple[FeatureDefinition, ...] = (
    FeatureDefinition(
        key="processing_minutes_monthly",
        name="Monthly Processing Minutes",
        description="Maximum audio/video processing and transcription minutes per billing period.",
        value_type="limit",
        unit="minutes",
        reset_period="monthly",
        default_limit=60,
    ),
    FeatureDefinition(
        key="storage_bytes",
        name="Workspace Storage",
        description="Maximum total media and rendered clip storage per workspace.",
        value_type="limit",
        unit="bytes",
        reset_period="lifetime",
        default_limit=2 * 1024**3,
    ),
    FeatureDefinition(
        key="max_upload_size_bytes",
        name="Max Single Upload Size",
        description="Maximum allowed file size per source media upload.",
        value_type="limit",
        unit="bytes",
        reset_period="none",
        default_limit=524_288_000,
    ),
    FeatureDefinition(
        key="clip_exports_monthly",
        name="Monthly Clip Exports",
        description="Maximum vertical 9:16 captioned clips exported per billing period.",
        value_type="limit",
        unit="count",
        reset_period="monthly",
        default_limit=5,
    ),
    FeatureDefinition(
        key="kuro_credits_monthly",
        name="Monthly Kuro Credits",
        description="Monthly credit budget for Kuro AI assistant and highlight intelligence.",
        value_type="limit",
        unit="credits",
        reset_period="monthly",
        default_limit=20,
    ),
    FeatureDefinition(
        key="social_accounts",
        name="Connected Social Accounts",
        description="Maximum number of connected publishing/analytics social accounts.",
        value_type="limit",
        unit="accounts",
        reset_period="none",
        default_limit=1,
    ),
    FeatureDefinition(
        key="team_seats",
        name="Workspace Team Seats",
        description="Maximum number of members allowed in a workspace.",
        value_type="limit",
        unit="seats",
        reset_period="none",
        default_limit=1,
    ),
    FeatureDefinition(
        key="export_resolution",
        name="Max Export Resolution",
        description="Maximum clip export resolution profile.",
        value_type="string",
        default_config={"value": "720p"},
    ),
    FeatureDefinition(
        key="custom_branding_watermark_removal",
        name="Watermark Removal & Custom Branding",
        description="Export clips without Kureator watermark and apply custom brand styles.",
        value_type="boolean",
        default_bool=False,
    ),
    FeatureDefinition(
        key="priority_processing",
        name="Priority Processing Queue",
        description="Prioritize FFmpeg clip rendering and transcription jobs in worker queues.",
        value_type="boolean",
        default_bool=False,
    ),
    FeatureDefinition(
        key="kuro_ai_assistant",
        name="Kuro AI Assistant",
        description="Access to Kuro AI planning and content assistance.",
        value_type="boolean",
        default_bool=True,
    ),
    FeatureDefinition(
        key="auto_captions",
        name="Burned-In Auto Captions",
        description="Enable automatic ASS caption styling and burn-in during clip rendering.",
        value_type="boolean",
        default_bool=True,
    ),
    FeatureDefinition(
        key="livestream_intelligence",
        name="Livestream Intelligence",
        description="Real-time livestream clipping, OBS integration, and live Kuro cues.",
        value_type="boolean",
        default_bool=False,
        is_future_capability=True,
    ),
    FeatureDefinition(
        key="api_access",
        name="Programmatic API Access",
        description="Enable workspace API keys and headless automation endpoints.",
        value_type="boolean",
        default_bool=False,
        is_future_capability=True,
    ),
    FeatureDefinition(
        key="render_quality_preset",
        name="Render Quality Profile",
        description="Structured render encoding profile and max export resolution.",
        value_type="json",
        default_config={"max_height": 1280, "preset": "medium"},
        is_future_capability=True,
    ),
)

FEATURE_REGISTRY: dict[str, FeatureDefinition] = {
    item.key: item for item in _FEATURE_DEFINITIONS
}


def get_feature_definition(feature_key: str) -> FeatureDefinition:
    """Return the registered feature definition or raise a structured 422 ApiError."""
    definition = FEATURE_REGISTRY.get(feature_key)
    if definition is None:
        raise ApiError(
            status_code=422,
            code="UNKNOWN_FEATURE_KEY",
            message=f"Feature '{feature_key}' is not registered in the entitlement registry.",
            details={"feature_key": feature_key},
        )
    return definition


def list_feature_definitions(*, include_future: bool = True) -> list[FeatureDefinition]:
    """Return all registered feature definitions in deterministic order."""
    if include_future:
        return list(_FEATURE_DEFINITIONS)
    return [item for item in _FEATURE_DEFINITIONS if not item.is_future_capability]


def validate_entitlement_values(
    *,
    feature_key: str,
    value_type: str,
    limit_value: int | None,
    is_unlimited: bool,
    bool_value: bool | None,
    config_json: dict[str, Any] | None,
) -> FeatureDefinition:
    """Validate an entitlement payload against the centralized feature registry."""
    definition = get_feature_definition(feature_key)
    if value_type != definition.value_type:
        raise ApiError(
            status_code=422,
            code="ENTITLEMENT_TYPE_MISMATCH",
            message=(
                f"Feature '{feature_key}' requires value_type='{definition.value_type}', "
                f"got '{value_type}'."
            ),
            details={
                "feature_key": feature_key,
                "expected_value_type": definition.value_type,
                "actual_value_type": value_type,
            },
        )

    if definition.value_type == "limit":
        if is_unlimited:
            if limit_value is not None:
                raise ApiError(
                    status_code=422,
                    code="INVALID_ENTITLEMENT_VALUE",
                    message="limit_value must be null when is_unlimited is true.",
                )
        else:
            if limit_value is None or limit_value < 0:
                raise ApiError(
                    status_code=422,
                    code="INVALID_ENTITLEMENT_VALUE",
                    message="limit_value must be a non-negative integer when is_unlimited is false.",
                )
    elif definition.value_type == "boolean":
        if bool_value is None:
            raise ApiError(
                status_code=422,
                code="INVALID_ENTITLEMENT_VALUE",
                message="bool_value is required for boolean entitlements.",
            )
    elif definition.value_type in ("string", "json"):
        if config_json is None:
            raise ApiError(
                status_code=422,
                code="INVALID_ENTITLEMENT_VALUE",
                message=f"config_json is required for {definition.value_type} entitlements.",
            )

    return definition
