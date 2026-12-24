from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.mt5.exceptions import MT5Error
from app.mt5.live_client import MT5LiveClient

logger = get_logger(__name__)


def main() -> int:
    settings = get_settings()
    configure_logging(log_level=settings.log_level, app_env=settings.app_env)

    client = MT5LiveClient(settings)
    try:
        client.connect()
        terminal = client.get_terminal_info()
        account = client.get_account_info()
        positions = client.get_positions()

        print("MT5 connected successfully (demo verified)")
        print(f"Terminal: {terminal.name} (build={terminal.build}, connected={terminal.connected})")
        print(
            f"Account: login={account.login}, server={account.server}, "
            f"mode={account.trade_mode.value}, currency={account.currency}, "
            f"balance={account.balance}, equity={account.equity}, margin_free={account.margin_free}"
        )
        print(f"Open positions: {len(positions)}")
        return 0
    except MT5Error as exc:
        logger.error("mt5_diagnostic_failed", extra={"error": str(exc)})
        print(f"MT5 diagnostic check failed: {exc}")
        return 1
    finally:
        client.disconnect()
        print("MT5 connection closed")


if __name__ == "__main__":
    raise SystemExit(main())
