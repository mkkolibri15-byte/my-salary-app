from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime, timedelta
import calendar

app = FastAPI()

# Разрешаем запросы с любых фронтендов (для MVP)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Константы 2026
MROT_2026 = 27093
MSP_THRESHOLD_FACTOR = 1.5 # Порог для МСП (1.5 МРОТ)
LIMIT_BASE_2026 = 2979000

class CalcRequest(BaseModel):
    full_salary: float
    fte: float
    is_msp: bool
    trauma_rate: float  # например 0.002
    advance_day: int
    final_day: int
    month: int
    year: int = 2026

def get_payment_date(day, month, year):
    """Корректировка даты (если выпадает на выходной, обычно платят заранее)"""
    last_day = calendar.monthrange(year, month)[1]
    target_day = min(day, last_day)
    dt = datetime(year, month, target_day)
    if dt.weekday() == 5: # Суббота
        dt -= timedelta(days=1)
    elif dt.weekday() == 6: # Воскресенье
        dt -= timedelta(days=2)
    return dt

@app.post("/api/calculate")
async function calculate(req: CalcRequest):
    month_salary = round(req.full_salary * req.fte, 2)
    
    # 1. НДФЛ (упрощенно для одного месяца, без учета накопления с начала года)
    # В реальном приложении нужно передавать доход с начала года для прогрессии
    ndfl = round(month_salary * 0.13)
    to_hand = month_salary - ndfl
    
    # 2. Страховые взносы (МСП 2026)
    if req.is_msp:
        mrot_part = min(month_salary, MROT_2026 * MSP_THRESHOLD_FACTOR)
        excess_part = max(0, month_salary - mrot_part)
        vznosy = round(mrot_part * 0.30 + excess_part * 0.15, 2)
    else:
        vznosy = round(month_salary * 0.30, 2)
        
    trauma = round(month_salary * req.trauma_rate, 2)
    total_vznosy = vznosy + trauma

    # 3. Календарь платежей
    adv_date = get_payment_date(req.advance_day, req.month, req.year)
    # Зарплата платится в следующем месяце
    next_m = req.month + 1 if req.month < 12 else 1
    next_y = req.year if req.month < 12 else req.year + 1
    final_date = get_payment_date(req.final_day, next_m, next_y)

    calendar_events = [
        {"date": adv_date.strftime("%d.%m.%Y"), "task": "Выплата аванса сотруднику", "amount": round(month_salary * 0.4, 2)},
        {"date": final_date.strftime("%d.%m.%Y"), "task": "Выплата остатка зарплаты", "amount": round(to_hand - (month_salary * 0.4), 2)},
        {"date": final_date.strftime("%d.%m.%Y"), "task": "НДФЛ в бюджет (не позднее дня выплаты)", "amount": ndfl},
        {"date": f"15.{next_m:02d}.{next_y}", "task": "Взносы на травматизм (СФР)", "amount": trauma},
        {"date": f"28.{next_m:02d}.{next_y}", "task": "Единый налоговый платеж (Взносы ФНС)", "amount": vznosy}
    ]

    return {
        "summary": {
            "accrued": month_salary,
            "ndfl": ndfl,
            "to_hand": to_hand,
            "employer_vznosy": total_vznosy,
            "total_cost": month_salary + total_vznosy
        },
        "calendar": sorted(calendar_events, key=lambda x: datetime.strptime(x['date'], "%d.%m.%Y"))
    }