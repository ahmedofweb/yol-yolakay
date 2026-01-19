from fastapi import FastAPI
from app.routers import users, driver_profiles, journeys, bookings, payments, chat, test, auth, car, message, notifications_ws
from app import models, database
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI


app = FastAPI()


@app.on_event("startup")
def on_startup():
    # Create all tables when the app starts
    models.Base.metadata.create_all(bind=database.engine)


# ✅ Allow WebSocket and API connections from anywhere (for local testing)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # or specify ["http://localhost:3000", "https://hoppscotch.io"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"message": "Yo'l Yo'lakay API is running 🚗"}


# Routers
app.include_router(users.router)
app.include_router(driver_profiles.router)
app.include_router(journeys.router)
app.include_router(bookings.router)
app.include_router(payments.router)
app.include_router(chat.router)
app.include_router(auth.router)
app.include_router(car.router)
app.include_router(message.router)
app.include_router(notifications_ws.router)
app.include_router(test.router)



