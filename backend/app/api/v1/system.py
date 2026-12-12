import logging
from xml.sax.saxutils import escape

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_optional, get_db
from app.core.constants import ProductStatus
from app.crud.admin import crud_admin
from app.models import Category, Product, User
from app.schemas import ContactMessageCreate, SystemFeedbackCreate, SystemFeedbackResponse
from app.services.contact_relay import forward_contact_message

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/system", tags=["system"])


@router.post("/feedback", response_model=SystemFeedbackResponse, status_code=status.HTTP_201_CREATED)
def post_feedback(
    feedback_in: SystemFeedbackCreate,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Feedback from a logged-in user, or from a guest who leaves an email."""
    if not current_user and not feedback_in.guest_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Guest email required for non-authenticated users"
        )
    return crud_admin.create_feedback(db, feedback_in, user_id=current_user.user_id if current_user else None)


@router.post("/contact", response_model=SystemFeedbackResponse, status_code=status.HTTP_201_CREATED)
def post_contact_message(
    message_in: ContactMessageCreate,
    background_tasks: BackgroundTasks,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Contact form: stored as feedback, then relayed to the Apps Script helpdesk sheet."""
    subject = message_in.subject or "Liên hệ từ website"
    content = f"{message_in.message}\n\n— {message_in.full_name} | {message_in.phone or 'N/A'}"
    feedback = crud_admin.create_feedback(
        db,
        SystemFeedbackCreate(guest_email=message_in.email, subject=subject, content=content),
        user_id=current_user.user_id if current_user else None,
    )

    background_tasks.add_task(
        forward_contact_message,
        {
            "feedbackId": feedback.feedback_id,
            "fullName": message_in.full_name,
            "email": message_in.email,
            "phone": message_in.phone or "",
            "subject": subject,
            "message": message_in.message,
            "source": "web",
        },
    )
    logger.info("Contact message received", extra={"feedback_id": feedback.feedback_id})
    return feedback


@router.get("/sitemap.xml")
def get_sitemap_xml(request: Request, db: Session = Depends(get_db)):
    """Dynamic XML sitemap for search engine crawlers (Technical SEO - Ch6)."""
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
    host = request.headers.get("host") or "127.0.0.1:8080"
    base_url = f"{proto}://{host}".rstrip("/")

    static_pages = [
        ("/home", "daily", "1.0"),
        ("/shop", "hourly", "0.9"),
        ("/policies", "monthly", "0.6"),
        ("/contact", "monthly", "0.5"),
    ]
    urls_xml = []
    for path, freq, prio in static_pages:
        urls_xml.append(
            f"  <url>\n"
            f"    <loc>{escape(base_url + path)}</loc>\n"
            f"    <changefreq>{freq}</changefreq>\n"
            f"    <priority>{prio}</priority>\n"
            f"  </url>"
        )

    products = (
        db.query(Product)
        .join(Category, Product.category_id == Category.category_id)
        .filter(
            Product.status == ProductStatus.APPROVED,
            Product.is_deleted == False,
            Category.is_deleted == False,
            Category.is_active == True,
        )
        .order_by(Product.created_at.desc())
        .limit(500)
        .all()
    )
    for p in products:
        ident = p.slug or str(p.product_id)
        lastmod = (p.updated_at or p.created_at).strftime("%Y-%m-%d") if (p.updated_at or p.created_at) else ""
        lastmod_tag = f"\n    <lastmod>{lastmod}</lastmod>" if lastmod else ""
        urls_xml.append(
            f"  <url>\n"
            f"    <loc>{escape(f'{base_url}/shop/product/{ident}')}</loc>{lastmod_tag}\n"
            f"    <changefreq>weekly</changefreq>\n"
            f"    <priority>0.8</priority>\n"
            f"  </url>"
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls_xml)
        + "\n</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml")
