from decimal import Decimal

from app.core.logging import get_logger
from app.execution.exceptions import ExecutionValidationError
from app.mt5.schemas import AccountInfo, SymbolInfo

logger = get_logger(__name__)


def calculate_position_size(
    account: AccountInfo,
    symbol_info: SymbolInfo,
    *,
    entry_price: float,
    stop_loss: float,
    risk_fraction: float,
) -> float:
    """Compute conservative lot size for USD-quoted pairs, rounded down to volume_step."""
    if account.equity <= 0:
        raise ExecutionValidationError("Account equity must be positive for position sizing")
    if risk_fraction <= 0 or risk_fraction > 0.05:
        raise ExecutionValidationError(f"Invalid risk_fraction: {risk_fraction}")

    stop_distance = abs(entry_price - stop_loss)
    if stop_distance <= 0:
        raise ExecutionValidationError("Stop-loss distance must be positive")
    if symbol_info.contract_size <= 0 or symbol_info.volume_step <= 0:
        raise ExecutionValidationError("Invalid broker symbol contract_size or volume_step")

    risk_amount = account.equity * risk_fraction
    raw_lots = risk_amount / (stop_distance * symbol_info.contract_size)

    step_dec = Decimal(str(symbol_info.volume_step))
    steps = int(Decimal(str(raw_lots)) // step_dec)
    volume = float(Decimal(steps) * step_dec)
    volume = min(volume, symbol_info.volume_max)

    if volume < symbol_info.volume_min:
        logger.warning(
            "position_size_below_minimum",
            extra={
                "symbol": symbol_info.name,
                "raw_lots": round(raw_lots, 6),
                "volume_min": symbol_info.volume_min,
            },
        )
        raise ExecutionValidationError(
            f"Calculated volume {volume} is below broker minimum {symbol_info.volume_min}"
        )

    logger.info(
        "position_size_calculated",
        extra={
            "symbol": symbol_info.name,
            "equity": account.equity,
            "risk_fraction": risk_fraction,
            "volume": volume,
        },
    )
    return volume
