import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typing import Optional
from bot.config import PREPAYMENT_PERCENT, logger

class PaymentService:
    async def create_payment(self, booking_id: int, amount: int, description: str) -> str:
        logger.info(f"[PaymentStub] create booking={booking_id} amount={amount}")
        return f"https://example.com/pay?booking={booking_id}&amount={amount}"

    async def verify_payment(self, payment_id: str) -> bool:
        logger.info(f"[PaymentStub] verify id={payment_id}")
        return True

    async def refund(self, payment_id: str, amount: Optional[int] = None) -> bool:
        logger.info(f"[PaymentStub] refund id={payment_id}")
        return True

    def deposit_amount(self, total_price: int) -> int:
        return round(total_price * PREPAYMENT_PERCENT / 100)
