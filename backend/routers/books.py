"""Book Management CRUD routes (midterm MVP), mounted under /api/books."""

from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models.book import Book
from schemas.book import BookCreate, BookUpdate, BookResponse

router = APIRouter(prefix="/api/books")


# ---------------------------------------------------------------------------
# CRUD – Create Book
# ---------------------------------------------------------------------------
@router.post("", response_model=BookResponse, status_code=201)
def create_book(book: BookCreate, db: Session = Depends(get_db)):
    """Create a new book in the database."""
    # If available_copies not provided in the schema, it defaults to total_copies via Pydantic
    available = book.available_copies if book.available_copies is not None else book.total_copies

    # Validate: available copies cannot exceed total copies
    if available > book.total_copies:
        raise HTTPException(
            status_code=422,
            detail="Available copies cannot exceed total copies",
        )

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
    )

    try:
        db.add(db_book)
        db.commit()
        db.refresh(db_book)
        return db_book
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
    db: Session = Depends(get_db),
):
    """Retrieve all books, with optional search and category filtering."""
    query = db.query(Book)

    if search:
        query = query.filter(
            (Book.title.ilike(f"%{search}%"))
            | (Book.author.ilike(f"%{search}%"))
            | (Book.isbn.ilike(f"%{search}%"))
        )

    if category:
        query = query.filter(Book.category.ilike(f"%{category}%"))

    books = query.order_by(Book.created_at.desc()).all()
    return books


# ---------------------------------------------------------------------------
# Dashboard Statistics
# (Defined BEFORE /api/books/{book_id} so "stats" is not treated as an id.)
# ---------------------------------------------------------------------------
@router.get("/stats", response_model=dict)
def get_stats(db: Session = Depends(get_db)):
    """Return dashboard statistics calculated from actual database records."""
    total_titles = db.query(Book).count()
    total_copies_result = db.query(Book.total_copies).all()
    available_copies_result = db.query(Book.available_copies).all()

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
def read_book(book_id: int, db: Session = Depends(get_db)):
    """Retrieve one specific book by ID."""
    db_book = db.query(Book).filter(Book.id == book_id).first()
    if not db_book:
        raise HTTPException(status_code=404, detail="Book not found")
    return db_book


# ---------------------------------------------------------------------------
# CRUD – Update Book
# ---------------------------------------------------------------------------
@router.put("/{book_id}", response_model=BookResponse)
def update_book(book_id: int, book: BookUpdate, db: Session = Depends(get_db)):
    """Update an existing book."""
    db_book = db.query(Book).filter(Book.id == book_id).first()
    if not db_book:
        raise HTTPException(status_code=404, detail="Book not found")

    # Apply updates only for fields that are provided (not None)
    update_data = book.model_dump(exclude_none=True)
    for key, value in update_data.items():
        setattr(db_book, key, value)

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
        return db_book
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A book with this ISBN already exists")


# ---------------------------------------------------------------------------
# CRUD – Delete Book
# ---------------------------------------------------------------------------
@router.delete("/{book_id}", status_code=204)
def delete_book(book_id: int, db: Session = Depends(get_db)):
    """Delete a book by ID."""
    db_book = db.query(Book).filter(Book.id == book_id).first()
    if not db_book:
        raise HTTPException(status_code=404, detail="Book not found")
    db.delete(db_book)
    db.commit()
    return JSONResponse(status_code=204, content={})
