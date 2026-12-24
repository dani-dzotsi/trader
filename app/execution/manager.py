from app.core.config import Settings
from app.core.logging import get_logger
from app.execution.exceptions import ExecutionAuthorizationError, ExecutionValidationError
from app.execution.models import OrderStatus, TradeOrder
from app.execution.repository import TradeOrderRepository
from app.mt5.client import MT5Client
from app.mt5.exceptions import MT5ConnectionError
from app.mt5.schemas import OrderRequest, OrderSide, TradeMode

logger = get_logger(__name__)


def _validate_order_geometry(request: OrderRequest) -> None:
    if request.volume <= 0 or request.price <= 0:
        raise ExecutionValidationError("Order volume and price must be positive")

    if request.side == OrderSide.BUY:
        if not (request.stop_loss < request.price < request.take_profit):
            raise ExecutionValidationError(
                "BUY order requires stop_loss < price < take_profit"
            )
    elif request.side == OrderSide.SELL:
        if not (request.take_profit < request.price < request.stop_loss):
            raise ExecutionValidationError(
                "SELL order requires take_profit < price < stop_loss"
            )


class ExecutionManager:
    """Risk-gated, idempotent demo order execution and reconciliation coordinator."""

    def __init__(
        self,
        settings: Settings,
        mt5_client: MT5Client,
        repository: TradeOrderRepository,
    ) -> None:
        self._settings = settings
        self._mt5 = mt5_client
        self._repo = repository

    def _enforce_demo_authorization(self, *, explicit_authorization: bool) -> None:
        if not explicit_authorization:
            logger.warning("execution_denied_missing_explicit_authorization")
            raise ExecutionAuthorizationError("Explicit authorization flag is required")
        if not self._settings.trading_enabled:
            logger.warning("execution_denied_trading_disabled")
            raise ExecutionAuthorizationError("TRADING_ENABLED is false")
        if self._settings.trading_mode.lower() != "demo":
            logger.error(
                "execution_denied_non_demo_mode",
                extra={"trading_mode": self._settings.trading_mode},
            )
            raise ExecutionAuthorizationError("Only demo trading mode is permitted in Phase 1")

    def submit_demo_order(
        self,
        request: OrderRequest,
        *,
        explicit_authorization: bool = False,
    ) -> TradeOrder:
        """Validate, authorize, and submit an idempotent demo order."""
        existing = self._repo.get_by_idempotency_key(request.idempotency_key)
        if existing is not None:
            logger.info(
                "execution_idempotent_hit",
                extra={"idempotency_key": request.idempotency_key, "status": existing.status},
            )
            return existing

        self._enforce_demo_authorization(explicit_authorization=explicit_authorization)
        _validate_order_geometry(request)

        account = self._mt5.get_account_info()
        if account.trade_mode != TradeMode.DEMO:
            logger.error(
                "execution_denied_non_demo_account",
                extra={"trade_mode": account.trade_mode.value},
            )
            raise ExecutionAuthorizationError("Connected MT5 account is not a demo account")

        symbol_info = self._mt5.get_symbol_info(request.symbol)
        if not symbol_info.trade_allowed:
            raise ExecutionValidationError(f"Trading disabled for symbol '{request.symbol}'")

        check_result = self._mt5.check_order(request)
        if not check_result.valid:
            logger.warning(
                "execution_order_check_rejected",
                extra={
                    "idempotency_key": request.idempotency_key,
                    "retcode": check_result.retcode,
                    "comment": check_result.comment,
                },
            )
            self._repo.create_order(request, status=OrderStatus.PENDING)
            return self._repo.mark_rejected(
                request.idempotency_key,
                retcode=check_result.retcode,
                error_reason=f"order_check failed: {check_result.comment}",
            )

        self._repo.create_order(request, status=OrderStatus.PENDING)

        try:
            result = self._mt5.send_order(request)
        except MT5ConnectionError as exc:
            logger.error(
                "execution_send_uncertain_timeout",
                extra={"idempotency_key": request.idempotency_key, "error": str(exc)},
            )
            self._repo.mark_unknown(request.idempotency_key, error_reason=str(exc))
            raise

        if not result.success:
            logger.warning(
                "execution_broker_rejected",
                extra={
                    "idempotency_key": request.idempotency_key,
                    "retcode": result.retcode,
                    "comment": result.comment,
                },
            )
            return self._repo.mark_rejected(
                request.idempotency_key,
                retcode=result.retcode,
                error_reason=result.comment or "Broker rejected order",
            )

        logger.info(
            "execution_order_filled",
            extra={
                "idempotency_key": request.idempotency_key,
                "order_id": result.order_id,
                "deal_id": result.deal_id,
                "position_id": result.position_id,
            },
        )
        return self._repo.mark_filled(
            request.idempotency_key,
            retcode=result.retcode,
            broker_order_id=result.order_id,
            broker_deal_id=result.deal_id,
            broker_position_id=result.position_id,
        )

    def reconcile_pending_orders(self) -> list[TradeOrder]:
        """Reconcile UNKNOWN/SUBMITTED orders against actual MT5 deals and positions."""
        unresolved = self._repo.list_unresolved()
        if not unresolved:
            return []

        deals = self._mt5.get_deals()
        reconciled: list[TradeOrder] = []

        for order in unresolved:
            matched_deal = next(
                (
                    d
                    for d in deals
                    if d.comment == order.idempotency_key
                    or (order.broker_order_id is not None and d.order_id == order.broker_order_id)
                ),
                None,
            )
            if matched_deal is not None:
                updated = self._repo.mark_filled(
                    order.idempotency_key,
                    retcode=10009,
                    broker_order_id=matched_deal.order_id,
                    broker_deal_id=matched_deal.deal_id,
                    broker_position_id=matched_deal.position_id,
                )
                logger.info(
                    "reconciliation_matched_fill",
                    extra={
                        "idempotency_key": order.idempotency_key,
                        "deal_id": matched_deal.deal_id,
                    },
                )
                reconciled.append(updated)
            else:
                updated = self._repo.mark_reconciled_unfilled(
                    order.idempotency_key,
                    reason="No matching broker deal found during reconciliation",
                )
                logger.warning(
                    "reconciliation_no_fill_found",
                    extra={"idempotency_key": order.idempotency_key},
                )
                reconciled.append(updated)

        return reconciled
