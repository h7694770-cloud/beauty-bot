import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import re
from pydantic import BaseModel, Field, validator
from typing import Optional, List
from bot.models.enums import BookingStatus, ServiceKey, NotificationChannel

def _validate_phone_str(v): return bool(re.match(r'^[\+]?[7,8][\s\-\.]?\(?[0-9]{3}\)?[\s\-\.]?[0-9]{3}[\s\-\.]?[0-9]{2}[\s\-\.]?[0-9]{2}$', v))
def _format_phone_str(v):
    d = re.sub(r'\D', '', v)
    if d.startswith('8') and len(d)==11: d='7'+d[1:]
    elif len(d)==10: d='7'+d
    return '+'+d

class ClientCreate(BaseModel):
    user_id: int; username: Optional[str]=None; first_name: str=Field(...,min_length=1); last_name: Optional[str]=None; phone: Optional[str]=None
    @validator('phone',pre=True)
    def val_phone(cls,v):
        if v is None: return None
        if not _validate_phone_str(v): raise ValueError('bad phone')
        return _format_phone_str(v)

class ClientUpdate(BaseModel):
    phone: Optional[str]=None; notes: Optional[str]=None

class ClientOut(BaseModel):
    id: int; user_id: int; username: Optional[str]; first_name: str; last_name: Optional[str]
    phone: Optional[str]; created_at: Optional[str]; last_visit: Optional[str]
    total_visits: int=0; notes: Optional[str]
    @property
    def full_name(self): return f"{self.first_name} {self.last_name or ''}".strip()
    @property
    def display_username(self): return f"@{self.username}" if self.username else "нет username"

class BookingCreate(BaseModel):
    user_id: int; client_name: str=Field(...,min_length=2); phone: str
    service: ServiceKey; master: str; booking_date: str; booking_time: str
    duration: int=Field(...,gt=0,le=480); price: int=Field(...,ge=0); client_id: Optional[int]=None

class BookingOut(BaseModel):
    id: int; user_id: int; user_name: Optional[str]; phone: Optional[str]
    service: str; master: str; date: str; time: str; duration: Optional[int]
    status: BookingStatus; price: Optional[int]; client_id: Optional[int]
    service_name: str=""; master_name: str=""

class SlotInfo(BaseModel):
    time: str; score: int=100; badge: Optional[str]=None; is_recommended: bool=False
    @property
    def display(self): return f"{self.time} {'⭐' if self.is_recommended else ''}".strip()

class ClientPreferences(BaseModel):
    user_id: int; reminder_1day: bool=True; reminder_1hour: bool=True
    notification_channel: NotificationChannel=NotificationChannel.TELEGRAM

class PaymentCreate(BaseModel):
    booking_id: int; amount: int=Field(...,gt=0); description: str
