from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from .. import schemas, crud, database
from ..websocket.manager_instance import notification_manager  # <-- shared global manager

router = APIRouter(prefix="/payments", tags=["payments"])


# Database session dependency
def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ----------------------------------------------------
# Create Payment (Pending)
# ----------------------------------------------------
@router.post("/", response_model=schemas.Payment)
async def create_payment(payment: schemas.PaymentCreate, db: Session = Depends(get_db)):
    """
    Create a pending payment manually.
    Sends a real-time notification to the user.
    """
    try:
        created = crud.create_payment(db=db, payment=payment)

        # 🔔 Notify the passenger
        await notification_manager.send_personal_notification(
            created.booking.user_id,
            {
                "type": "payment_created",
                "payment_id": created.id,
                "status": created.status,
                "amount": created.amount,
                "message": "Payment has been initiated.",
            },
        )

        return created

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ----------------------------------------------------
# Get Payment List
# ----------------------------------------------------
@router.get("", response_model=list[schemas.Payment])
@router.get("/", response_model=list[schemas.Payment])
def read_payments(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return crud.get_payments(db=db, skip=skip, limit=limit)


# ----------------------------------------------------
# Capture Payment
# ----------------------------------------------------
@router.post("/{payment_id}/capture", response_model=schemas.Payment)
async def capture_payment(payment_id: int, db: Session = Depends(get_db)):
    """
    Capture (complete) a payment manually.
    Sends real-time notification to the passenger.
    """
    payment = crud.get_payment(db=db, payment_id=payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    if payment.status != "pending":
        raise HTTPException(status_code=400, detail=f"Payment already {payment.status}")

    try:
        # Simulated Payme SDK result
        success = True

        payment.status = "paid" if success else "failed"

        db.add(payment)
        db.commit()
        db.refresh(payment)

        # 🔔 Notify user of payment result
        await notification_manager.send_personal_notification(
            payment.booking.user_id,
            {
                "type": "payment_update",
                "payment_id": payment.id,
                "status": payment.status,
                "amount": payment.amount,
                "message": f"Your payment is now {payment.status}.",
            },
        )

        return payment

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
