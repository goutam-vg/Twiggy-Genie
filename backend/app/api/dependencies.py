"""Reusable FastAPI dependencies for database, authentication, and commerce services."""

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from ..core.config import Settings
from ..core.exceptions import MissingTokenError
from ..models import UserDocument
from ..repositories import (
    CartRepository,
    DishRepository,
    OrderConfirmationRepository,
    OrderRepository,
    RestaurantRepository,
    TokenRevocationRepository,
    UserRepository,
)
from ..services import (
    AuthService,
    AuthenticatedContext,
    CartService,
    DishDiscoveryService,
    ETAService,
    EligibilityService,
    MenuService,
    OrderService,
    OrderSimulatorService,
    RestaurantSearchService,
    RestaurantService,
)

_BEARER_SCHEME = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """Resolve Settings instance attached to the FastAPI app state."""
    return request.app.state.settings


def get_db(request: Request) -> Database:
    """Resolve PyMongo Database from FastAPI app state."""
    db = getattr(request.app.state, "db", None)
    if db is not None:
        return db
    return request.app.state.db_manager.get_database()


def get_auth_service(
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthService:
    """Construct AuthService backed by UserRepository and TokenRevocationRepository."""
    return AuthService(
        user_repo=UserRepository(db),
        revocation_repo=TokenRevocationRepository(db),
        settings=settings,
    )


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthenticatedContext:
    """Authenticate Bearer JWT token and resolve the active user context."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise MissingTokenError()
    return auth_service.authenticate_token(credentials.credentials)


def get_current_user(
    context: AuthenticatedContext = Depends(get_auth_context),
) -> UserDocument:
    """Return only the verified current user document."""
    return context.user


def get_eta_service(settings: Settings = Depends(get_app_settings)) -> ETAService:
    """Construct ETAService using configured delivery speed."""
    return ETAService(settings=settings)


def get_eligibility_service() -> EligibilityService:
    """Construct EligibilityService for diet and allergen validation."""
    return EligibilityService()


def get_restaurant_service(
    db: Database = Depends(get_db),
    eta_service: ETAService = Depends(get_eta_service),
    eligibility_service: EligibilityService = Depends(get_eligibility_service),
) -> RestaurantService:
    """Construct RestaurantService."""
    return RestaurantService(
        restaurant_repo=RestaurantRepository(db),
        dish_repo=DishRepository(db),
        eta_service=eta_service,
        eligibility_service=eligibility_service,
    )


def get_menu_service(
    db: Database = Depends(get_db),
    eta_service: ETAService = Depends(get_eta_service),
    eligibility_service: EligibilityService = Depends(get_eligibility_service),
) -> MenuService:
    """Construct MenuService."""
    return MenuService(
        restaurant_repo=RestaurantRepository(db),
        dish_repo=DishRepository(db),
        eta_service=eta_service,
        eligibility_service=eligibility_service,
    )


def get_restaurant_search_service(
    db: Database = Depends(get_db),
    eta_service: ETAService = Depends(get_eta_service),
    eligibility_service: EligibilityService = Depends(get_eligibility_service),
) -> RestaurantSearchService:
    """Construct RestaurantSearchService."""
    return RestaurantSearchService(
        restaurant_repo=RestaurantRepository(db),
        dish_repo=DishRepository(db),
        eta_service=eta_service,
        eligibility_service=eligibility_service,
    )


def get_cart_service(
    db: Database = Depends(get_db),
    eta_service: ETAService = Depends(get_eta_service),
    eligibility_service: EligibilityService = Depends(get_eligibility_service),
) -> CartService:
    """Construct CartService."""
    return CartService(
        cart_repo=CartRepository(db),
        restaurant_repo=RestaurantRepository(db),
        dish_repo=DishRepository(db),
        eligibility_service=eligibility_service,
        eta_service=eta_service,
    )


def get_order_service(
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    eta_service: ETAService = Depends(get_eta_service),
    eligibility_service: EligibilityService = Depends(get_eligibility_service),
) -> OrderService:
    """Construct OrderService."""
    return OrderService(
        db=db,
        cart_repo=CartRepository(db),
        restaurant_repo=RestaurantRepository(db),
        dish_repo=DishRepository(db),
        confirmation_repo=OrderConfirmationRepository(db),
        order_repo=OrderRepository(db),
        eligibility_service=eligibility_service,
        eta_service=eta_service,
        settings=settings,
    )


def get_order_simulator_service(
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OrderSimulatorService:
    """Construct OrderSimulatorService."""
    return OrderSimulatorService(
        order_repo=OrderRepository(db),
        settings=settings,
    )


def get_dish_discovery_service(
    db: Database = Depends(get_db),
    eta_service: ETAService = Depends(get_eta_service),
    eligibility_service: EligibilityService = Depends(get_eligibility_service),
) -> DishDiscoveryService:
    """Construct DishDiscoveryService."""
    rest_repo = RestaurantRepository(db)
    dish_repo = DishRepository(db)
    search_service = RestaurantSearchService(
        restaurant_repo=rest_repo,
        dish_repo=dish_repo,
        eta_service=eta_service,
        eligibility_service=eligibility_service,
    )
    return DishDiscoveryService(
        restaurant_repo=rest_repo,
        dish_repo=dish_repo,
        eta_service=eta_service,
        eligibility_service=eligibility_service,
        restaurant_search_service=search_service,
    )
