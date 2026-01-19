from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from datetime import timedelta, datetime

from .. import schemas, crud, models, database, config

router = APIRouter(
    prefix="/users",
    tags=["users"],
)

# ================= DB DEPENDENCY =================
def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ================= JWT AUTH =================
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/auth/token")

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, config.SECRET_KEY, algorithm=config.ALGORITHM)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, config.SECRET_KEY, algorithms=[config.ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None:
        raise credentials_exception
    return user

# ================= REGISTER =================
@router.post("/", response_model=schemas.User)
def register_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    # Email / Phone uniqueness
    if db.query(models.User).filter(models.User.email == user.email).first():
        raise HTTPException(status_code=409, detail="This email is already registered")
    if db.query(models.User).filter(models.User.phone == user.phone).first():
        raise HTTPException(status_code=409, detail="This phone number is already registered")

    return crud.create_user(db=db, user=user)

# ================= LOGIN / TOKEN =================
@router.post("/auth/token", response_model=schemas.Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = crud.authenticate_user(db, email=form_data.username, password=form_data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = create_access_token({"sub": user.email, "user_id": user.id, "is_driver": user.is_driver})
    return {"access_token": access_token, "token_type": "bearer"}

# ================= GET ALL USERS =================
@router.get("/", response_model=list[schemas.User])
def read_users(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return crud.get_users(db=db, skip=skip, limit=limit)

# ================= CURRENT USER =================
@router.get("/me", response_model=schemas.User)
def read_current_user(current_user: models.User = Depends(get_current_user)):
    return current_user

# ================= UPDATE CURRENT USER =================
@router.put("/me", response_model=schemas.User)
def update_current_user(user_update: schemas.UserUpdate,
                        current_user: models.User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    return crud.update_user(db=db, db_user=current_user, user_update=user_update)
