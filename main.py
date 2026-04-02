import os
import sys
from datetime import datetime, timedelta
import json

# Fix Django path - add the admin_panel folder to Python path
django_project_path = r'C:\Users\Sarath balaji\PycharmProjects\PythonProject36\admin_panel'
sys.path.insert(0, django_project_path)

# Set Django settings module
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'admin_panel.settings')

# Setup Django
import django

django.setup()

# Django imports
from django.contrib.auth.models import User
from django.contrib.auth import authenticate
from django.utils import timezone
from subscription_plans.models import SubscriptionPlan, UserSubscription

# FastAPI imports
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import uvicorn


# ============ PYDANTIC MODELS ============

# Auth models
class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user_id: int
    username: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str


# Course models
class CourseResponse(BaseModel):
    id: int
    title: str
    description: str
    instructor: str
    duration: int


class LessonResponse(BaseModel):
    id: int
    title: str
    content: str
    video_url: Optional[str]
    course_id: int
    order: int


# Subscription models
class SubscriptionPlanResponse(BaseModel):
    id: int
    name: str
    price: float
    duration_days: int
    is_active: bool


class UserSubscriptionResponse(BaseModel):
    plan_name: str
    start_date: datetime
    end_date: datetime
    is_active: bool
    days_remaining: int
    progress_percent: float


class PaymentIntentResponse(BaseModel):
    client_secret: str
    amount: float
    plan_name: str


class PaymentConfirmRequest(BaseModel):
    payment_intent_id: str
    plan_id: int


# Progress models
class ProgressUpdateRequest(BaseModel):
    course_id: int
    lesson_id: int
    completed: bool


class ProgressResponse(BaseModel):
    course_id: int
    completed_lessons: List[int]
    progress_percent: float


# ============ INITIALIZE FASTAPI ============

app = FastAPI(
    title="LMS Platform with Subscriptions",
    description="Learning Management System with Subscription-based Access",
    version="2.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security
security = HTTPBearer()

# Mock token storage (in production, use JWT)
active_tokens = {}


# ============ HELPER FUNCTIONS ============

def generate_token(user_id: int) -> str:
    """Generate a simple token (replace with JWT in production)"""
    token = f"token_{user_id}_{datetime.now().timestamp()}"
    active_tokens[token] = user_id
    return token


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current user from token"""
    token = credentials.credentials

    # Check if token exists
    if token not in active_tokens:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = active_tokens[token]
    try:
        user = User.objects.get(id=user_id)
        return user
    except User.DoesNotExist:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )


def check_course_access(user: User, course_id: int) -> bool:
    """Check if user has access to a course based on subscription"""
    try:
        subscription = UserSubscription.objects.get(user=user)
        if not subscription.is_active:
            return False
        if subscription.plan and subscription.plan.accessible_courses.filter(id=course_id).exists():
            return True
        return False
    except UserSubscription.DoesNotExist:
        return False


# ============ AUTHENTICATION ENDPOINTS ============

@app.post("/api/auth/register", response_model=TokenResponse)
async def register(user_data: RegisterRequest):
    """Register a new user"""
    # Check if user exists
    if User.objects.filter(username=user_data.username).exists():
        raise HTTPException(status_code=400, detail="Username already exists")

    if User.objects.filter(email=user_data.email).exists():
        raise HTTPException(status_code=400, detail="Email already exists")

    # Create user
    user = User.objects.create_user(
        username=user_data.username,
        email=user_data.email,
        password=user_data.password
    )

    # Generate token
    token = generate_token(user.id)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username
    }


@app.post("/api/auth/login", response_model=TokenResponse)
async def login(login_data: LoginRequest):
    """Login user"""
    user = authenticate(username=login_data.username, password=login_data.password)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )

    # Generate token
    token = generate_token(user.id)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username
    }


@app.post("/api/auth/logout")
async def logout(user: User = Depends(get_current_user)):
    """Logout user"""
    # Remove token
    # In production, you would blacklist the token
    return {"message": "Successfully logged out"}


@app.get("/api/auth/me", response_model=UserResponse)
async def get_current_user_info(user: User = Depends(get_current_user)):
    """Get current user information"""
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email
    }


# ============ COURSE ENDPOINTS ============

@app.get("/api/courses", response_model=List[CourseResponse])
async def get_courses(user: User = Depends(get_current_user)):
    """Get all available courses"""
    try:
        from core.models import Course
        courses = Course.objects.all()
        return [
            {
                "id": course.id,
                "title": course.title,
                "description": course.description,
                "instructor": getattr(course, 'instructor', 'Unknown'),
                "duration": getattr(course, 'duration', 10)
            }
            for course in courses
        ]
    except:
        # Return mock data if Course model doesn't exist
        return [
            {
                "id": 1,
                "title": "Python Basics",
                "description": "Learn Python programming",
                "instructor": "John Doe",
                "duration": 10
            },
            {
                "id": 2,
                "title": "Django Framework",
                "description": "Web development with Django",
                "instructor": "Jane Smith",
                "duration": 15
            }
        ]


@app.get("/api/courses/{course_id}/lessons", response_model=List[LessonResponse])
async def get_course_lessons(course_id: int, user: User = Depends(get_current_user)):
    """Get lessons for a specific course (with access control)"""
    # Check subscription access
    if not check_course_access(user, course_id):
        raise HTTPException(
            status_code=403,
            detail="You don't have access to this course. Please upgrade your subscription."
        )

    try:
        from core.models import Lesson
        lessons = Lesson.objects.filter(course_id=course_id).order_by('order')
        return [
            {
                "id": lesson.id,
                "title": lesson.title,
                "content": lesson.content,
                "video_url": getattr(lesson, 'video_url', None),
                "course_id": lesson.course_id,
                "order": lesson.order
            }
            for lesson in lessons
        ]
    except:
        # Return mock data
        return [
            {
                "id": i,
                "title": f"Lesson {i}",
                "content": f"Content for lesson {i}",
                "video_url": None,
                "course_id": course_id,
                "order": i
            }
            for i in range(1, 4)
        ]


# ============ SUBSCRIPTION ENDPOINTS ============

@app.get("/api/subscription/plans", response_model=List[SubscriptionPlanResponse])
async def get_subscription_plans(user: User = Depends(get_current_user)):
    """Get all available subscription plans"""
    plans = SubscriptionPlan.objects.filter(is_active=True)
    return [
        {
            "id": plan.id,
            "name": plan.name,
            "price": float(plan.price),
            "duration_days": plan.duration_days,
            "is_active": plan.is_active
        }
        for plan in plans
    ]


@app.get("/api/subscription/my-subscription", response_model=UserSubscriptionResponse)
async def get_my_subscription(user: User = Depends(get_current_user)):
    """Get current user's subscription status"""
    try:
        subscription = UserSubscription.objects.get(user=user)
        return {
            "plan_name": subscription.plan.name if subscription.plan else "No Plan",
            "start_date": subscription.start_date,
            "end_date": subscription.end_date,
            "is_active": subscription.is_active,
            "days_remaining": subscription.days_remaining,
            "progress_percent": subscription.progress_percent
        }
    except UserSubscription.DoesNotExist:
        raise HTTPException(status_code=404, detail="No subscription found")


@app.post("/api/subscription/create-payment/{plan_id}", response_model=PaymentIntentResponse)
async def create_payment_intent(plan_id: int, user: User = Depends(get_current_user)):
    """Create payment intent for subscription (mock version)"""
    try:
        plan = SubscriptionPlan.objects.get(id=plan_id, is_active=True)

        # Mock client secret (in production, use Stripe)
        mock_client_secret = f"mock_secret_{plan.id}_{user.id}_{datetime.now().timestamp()}"

        return {
            "client_secret": mock_client_secret,
            "amount": float(plan.price),
            "plan_name": plan.name
        }
    except SubscriptionPlan.DoesNotExist:
        raise HTTPException(status_code=404, detail="Plan not found")


@app.post("/api/subscription/confirm-payment")
async def confirm_payment(
        payment_data: PaymentConfirmRequest,
        user: User = Depends(get_current_user)
):
    """Confirm payment and activate subscription"""
    try:
        plan = SubscriptionPlan.objects.get(id=payment_data.plan_id)

        # Calculate end date
        end_date = timezone.now() + timedelta(days=plan.duration_days)

        # Create or update subscription
        subscription, created = UserSubscription.objects.update_or_create(
            user=user,
            defaults={
                'plan': plan,
                'end_date': end_date,
                'is_paid': True,
                'stripe_payment_intent_id': payment_data.payment_intent_id
            }
        )

        return {
            "message": "Subscription activated successfully",
            "plan_name": plan.name,
            "end_date": end_date,
            "is_active": True
        }
    except SubscriptionPlan.DoesNotExist:
        raise HTTPException(status_code=404, detail="Plan not found")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/subscription/check-access/{course_id}")
async def check_course_access_endpoint(course_id: int, user: User = Depends(get_current_user)):
    """Check if user has access to a specific course"""
    has_access = check_course_access(user, course_id)

    if has_access:
        return {"has_access": True, "message": "You have access to this course"}
    else:
        return {"has_access": False,
                "message": "You don't have access to this course. Please subscribe to a plan that includes this course."}


# ============ PROGRESS TRACKING ENDPOINTS ============

# Simple in-memory progress storage
user_progress = {}


@app.post("/api/progress/update")
async def update_progress(progress_data: ProgressUpdateRequest, user: User = Depends(get_current_user)):
    """Update user's lesson progress"""
    key = f"{user.id}_{progress_data.course_id}"

    if key not in user_progress:
        user_progress[key] = {
            "course_id": progress_data.course_id,
            "completed_lessons": []
        }

    completed = user_progress[key]["completed_lessons"]

    if progress_data.completed and progress_data.lesson_id not in completed:
        completed.append(progress_data.lesson_id)
    elif not progress_data.completed and progress_data.lesson_id in completed:
        completed.remove(progress_data.lesson_id)

    # Calculate progress percentage (assuming 10 lessons per course)
    total_lessons = 10
    progress_percent = (len(completed) / total_lessons) * 100

    user_progress[key]["progress_percent"] = progress_percent

    return {
        "message": "Progress updated",
        "progress_percent": progress_percent
    }


@app.get("/api/progress/{course_id}", response_model=ProgressResponse)
async def get_progress(course_id: int, user: User = Depends(get_current_user)):
    """Get user's progress for a course"""
    key = f"{user.id}_{course_id}"

    if key in user_progress:
        data = user_progress[key]
        return {
            "course_id": course_id,
            "completed_lessons": data["completed_lessons"],
            "progress_percent": data["progress_percent"]
        }
    else:
        return {
            "course_id": course_id,
            "completed_lessons": [],
            "progress_percent": 0.0
        }


# ============ HEALTH CHECK ============

@app.get("/")
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "2.0.0"
    }


# ============ RUN SERVER ============

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8001,
        reload=True
    )