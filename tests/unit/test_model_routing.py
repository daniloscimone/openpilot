import pytest

from openpilot.config import ProviderConfig, Settings
from openpilot.model_router import ModelRouter
from openpilot.models import Mode, Scope

LOCAL = ProviderConfig(model="local-model")
CLOUD = ProviderConfig(provider="openai", model="cloud-model", vision_verified=True)


def test_local_only_never_routes_vision_to_cloud():
    settings = Settings(reasoning=CLOUD, vision=CLOUD, provider_profiles={"local": LOCAL}, routing_policy="local-only")
    router = ModelRouter(settings, Scope(cloud_context=True))
    assert router.select(has_database=False, images=False).primary == LOCAL
    with pytest.raises(PermissionError, match="vision"):
        router.select(has_database=False, images=True)


def test_automatic_role_requires_cloud_context_grant():
    settings = Settings(reasoning=LOCAL, provider_profiles={"remote": CLOUD},
                        model_roles={"coding": "remote", "verification": "remote"}, routing_policy="automatic")
    offline = ModelRouter(settings, Scope(mode=Mode.CODING)).select(has_database=False, images=False)
    assert offline.primary == LOCAL and offline.verification is None
    allowed = ModelRouter(settings, Scope(mode=Mode.CODING, cloud_context=True)).select(
        has_database=False, images=False,
    )
    assert allowed.primary == allowed.verification == CLOUD
