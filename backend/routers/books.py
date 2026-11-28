"""Book routes, mounted under /api/books.

Books are the shared main resource. Every route needs a signed-in user, and
access follows core/group_access.py:
  * catalogue books (no owner/group, i.e. all pre-existing books): everyone
    signed in can view them; only admins can change them;
  * personal books: only the owner (and admins);
  * group books: group members can view; can_create / can_update / can_assign
    are required to create / edit / assign; the group owner can delete.
A book the user may not see answers 404, exactly like a missing book.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import log_event
from core.deps import get_current_user
from core.group_access import (
    book_permissions,
    check_assignee,
    get_group_access,
    require_permission,
    visible_books_filter,
)
from core.rbac import GroupPermission, is_admin
from database import get_db
from models.book import Book
from models.group import Group
from models.user import User
from schemas.book import BookCreate, BookUpdate, BookResponse

router = APIRouter(prefix="/api/books")


def book_out(db: Session, book: Book, user: User) -> BookResponse:
    """Book plus the signed-in user's permissions on it."""
    perms = book_permissions(db, book, user)
    return BookResponse.model_validate(book).model_copy(update={
        "can_edit": perms.can_edit, "can_delete": perms.can_delete, "can_assign": perms.can_assign,
    })


def _visible_query(db: Session, user: User):
    query = db.query(Book)
    condition = visible_books_filter(user)
    return query.filter(condition) if condition is not None else query


def _get_visible_book(db: Session, book_id: int, user: User):
    """(book, permissions); 404 if the book does not exist or is not visible."""
    db_book = db.query(Book).filter(Book.id == book_id).first()
    perms = book_permissions(db, db_book, user) if db_book else None
    if not db_book or not perms.can_view:
        raise HTTPException(status_code=404, detail="Book not found")
    return db_book, perms


# ---------------------------------------------------------------------------
# CRUD – Create Book
# ---------------------------------------------------------------------------
@router.post("", response_model=BookResponse, status_code=201)
def create_book(book: BookCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create a book: personal (default), in a group (group_id), or, for admins,
    a catalogue book (no group)."""
    # If available_copies not provided in the schema, it defaults to total_copies via Pydantic
    available = book.available_copies if book.available_copies is not None else book.total_copies

    # Validate: available copies cannot exceed total copies
    if available > book.total_copies:
        raise HTTPException(
            status_code=422,
            detail="Available copies cannot exceed total copies",
        )

    owner_id = None
    if book.group_id is not None:
        group = db.get(Group, book.group_id)
        if group is None:
            raise HTTPException(status_code=404, detail="Group not found")
        if not is_admin(user):
            access = get_group_access(db, book.group_id, user)
            require_permission(access, GroupPermission.CREATE, "add books to this group")
            if book.assigned_to_id is not None:
                require_permission(access, GroupPermission.ASSIGN, "assign books in this group")
        check_assignee(db, group, book.assigned_to_id)
    else:
        if book.assigned_to_id is not None:
            raise HTTPException(status_code=422, detail="Only group books can be assigned")
        # Admins add to the shared library catalogue; everyone else gets a personal book.
        owner_id = None if is_admin(user) else user.id

    db_book = Book(
        title=book.title.strip(),
        author=book.author.strip(),
        isbn=book.isbn.strip(),
        category=book.category.strip(),
        publisher=book.publisher.strip() if book.publisher else None,
        published_year=book.published_year,
        total_copies=book.total_copies,
        available_copies=available,
        description=book.description.strip() if book.description else None,
        owner_id=owner_id,
        group_id=book.group_id,
        assigned_to_id=book.assigned_to_id,
    )

    try:
        db.add(db_book)
        db.commit()
        db.refresh(db_book)
        return book_out(db, db_book, user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A book with this ISBN already exists",
        )


# ---------------------------------------------------------------------------
# CRUD – Read All Books (with search and filtering)
# ---------------------------------------------------------------------------
@router.get("", response_model=list[BookResponse])
def read_books(
    search: str = "",
    category: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Books the user may see, with optional search and category filtering."""
    query = _visible_query(db, user)

    if search:
        query = query.filter(
            (Book.title.ilike(f"%{search}%"))
            | (Book.author.ilike(f"%{search}%"))
            | (Book.isbn.ilike(f"%{search}%"))
        )

    if category:
        query = query.filter(Book.category.ilike(f"%{category}%"))

    books = query.order_by(Book.created_at.desc()).all()
    return [book_out(db, b, user) for b in books]


# ---------------------------------------------------------------------------
# Dashboard Statistics
# (Defined BEFORE /api/books/{book_id} so "stats" is not treated as an id.)
# ---------------------------------------------------------------------------
@router.get("/stats", response_model=dict)
def get_stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Dashboard statistics over the books the user may see."""
    books = _visible_query(db, user)
    total_titles = books.count()
    total_copies_result = books.with_entities(Book.total_copies).all()
    available_copies_result = books.with_entities(Book.available_copies).all()

    total_copies_sum = sum((c[0] or 0) for c in total_copies_result)
    total_available = sum((a[0] or 0) for a in available_copies_result)
    total_unavailable = total_copies_sum - total_available

    return {
        "total_titles": total_titles,
        "total_copies": total_copies_sum,
        "available_copies": total_available,
        "unavailable_copies": total_unavailable,
    }


# ---------------------------------------------------------------------------
# CRUD – Read Single Book
# ---------------------------------------------------------------------------
@router.get("/{book_id}", response_model=BookResponse)
def read_book(book_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Retrieve one specific book by ID."""
    db_book, _ = _get_visible_book(db, book_id, user)
    return book_out(db, db_book, user)


# ---------------------------------------------------------------------------
# CRUD – Update Book
# ---------------------------------------------------------------------------
@router.put("/{book_id}", response_model=BookResponse)
def update_book(book_id: int, book: BookUpdate, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """Update a book (needs edit permission; changing assigned_to_id needs assign)."""
    db_book, perms = _get_visible_book(db, book_id, user)

    # Apply updates only for fields that are provided (not None)
    update_data = book.model_dump(exclude_none=True)
    update_data.pop("assigned_to_id", None)
    assigning = "assigned_to_id" in book.model_fields_set

    if update_data and not perms.can_edit:
        raise HTTPException(status_code=403, detail="You do not have permission to edit this book")
    if assigning:
        if db_book.group_id is None:
            raise HTTPException(status_code=422, detail="Only group books can be assigned")
        if not perms.can_assign:
            raise HTTPException(status_code=403, detail="You do not have permission to assign this book")
        check_assignee(db, db.get(Group, db_book.group_id), book.assigned_to_id)

    for key, value in update_data.items():
        setattr(db_book, key, value)
    if assigning:
        db_book.assigned_to_id = book.assigned_to_id

    # If available_copies is being set explicitly, validate it
    if "available_copies" in update_data and db_book.total_copies is not None:
        if update_data["available_copies"] > db_book.total_copies:
            raise HTTPException(
                status_code=422,
                detail="Available copies cannot exceed total copies",
            )

    try:
        db.commit()
        db.refresh(db_book)
        return book_out(db, db_book, user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A book with this ISBN already exists")


def delete_book_record(db: Session, book: Book, actor_id: int, request: Request) -> None:
    """Delete one book and audit it (caller commits). Shared with the admin bulk delete."""
    log_event(db, "book_deleted", request=request, actor_id=actor_id, target_type="book",
              target_id=book.id, details={"book_id": book.id, "title": book.title,
                                          "isbn": book.isbn, "group_id": book.group_id})
    db.delete(book)


# ---------------------------------------------------------------------------
# CRUD – Delete Book
# ---------------------------------------------------------------------------
@router.delete("/{book_id}", status_code=204)
def delete_book(book_id: int, request: Request, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """Delete a book (personal: owner; group: group owner; catalogue: admin)."""
    db_book, perms = _get_visible_book(db, book_id, user)
    if not perms.can_delete:
        raise HTTPException(status_code=403, detail="You do not have permission to delete this book")
    delete_book_record(db, db_book, user.id, request)
    db.commit()
    return JSONResponse(status_code=204, content={})
