from dataclasses import dataclass

from .config import ProviderConfig, Settings
from .models import Mode, Scope


@dataclass(frozen=True)
class Route:
    primary: ProviderConfig
    vision: ProviderConfig | None
    verification: ProviderConfig | None
    role: str
    policy: str


class ModelRouter:
    def __init__(self, settings: Settings, scope: Scope):
        self.settings = settings
        self.scope = scope

    def eligible(self, model: ProviderConfig | None, *, visual: bool = False) -> bool:
        if not model or not model.model or not model.base_url:
            return False
        policy = self.settings.routing_policy
        if (policy == "local-only" and not model.local) or (policy == "cloud-only" and model.local):
            return False
        if not model.local and not self.scope.cloud_context:
            return False
        return not visual or model.vision_verified

    def select(self, *, has_database: bool, images: bool) -> Route:
        settings = self.settings
        role = "database" if has_database else "coding" if self.scope.mode == Mode.CODING else "general"
        pool = settings.provider_profiles
        preferred = pool.get(settings.model_roles.get(role, ""))
        if settings.routing_policy == "manual":
            primary = settings.reasoning if self.eligible(settings.reasoning) else None
        else:
            ordered = [preferred, settings.reasoning, *pool.values()]
            if settings.routing_policy in {"automatic", "local-first"} and not (preferred and self.eligible(preferred)):
                ordered.sort(key=lambda item: not (item and item.local))
            primary = next((item for item in ordered if self.eligible(item)), None)
        if primary is None:
            if not self.scope.cloud_context and any(
                item and item.model and not item.local
                for item in ([settings.reasoning] if settings.routing_policy == "manual"
                             else [settings.reasoning, *pool.values()])
            ) and settings.routing_policy != "local-only":
                raise PermissionError("Allow this site's context with /permissions cloud, then repeat the request.")
            raise PermissionError("No configured model matches the selected routing policy and context grant.")
        candidates = [pool.get(settings.model_roles.get("vision", "")), settings.vision, primary]
        if settings.routing_policy != "manual":
            candidates.extend(pool.values())
        vision = next((item for item in candidates if self.eligible(item, visual=True)), None)
        if images and vision is None:
            raise PermissionError("Choose a verified vision model allowed by the routing policy.")
        verifier = pool.get(settings.model_roles.get("verification", ""))
        return Route(primary, vision, verifier if self.eligible(verifier) else None, role, settings.routing_policy)
