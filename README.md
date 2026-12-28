# Game Course Website

A clean, modern website for selling online game development courses, with a focus on Unreal Engine. Built from scratch with Django 5.x, designed to run locally with `python manage.py runserver`.

> **Status:** Phase 2 (Course Catalog) is complete. Course and instructor management is available in the Django admin; the public website is next.

## Goal

Create a trustworthy, responsive course sales platform with a simple purchase-free enrollment flow, protected video lessons, and complete management through the Django admin.

## Planned Features

### 1. Homepage
- Clear introduction to the platform
- Available courses displayed as cards
- Simple, professional, and responsive design

### 2. Course System
- `Course` model with title, description, price, cover image, instructor, and related fields
- Course detail pages
- Published / draft status so unfinished courses stay hidden from visitors

### 3. Content Protection
- Video lessons served through controlled, enrollment-checked endpoints instead of exposing direct file URLs
- Protected or short-lived playback links
- Basic safeguards against casual downloading and screen-recording abuse, while acknowledging that no web playback system is completely DRM-proof

### 4. User System
- Registration, login, and logout
- Enrollment in courses
- A simple **My Courses** area for enrolled learners

### 5. Admin and Management
- Full control through the Django admin
- Easy management of courses, lessons, enrollments, and users

### 6. Tests and Documentation
- Basic automated tests for models, views, permissions, and enrollment access
- Clear setup and usage instructions in the README

## Technical Stack

- Python
- Django 5.x
- Pillow for image handling
- SQLite for local development
- HTML templates with clean, responsive CSS
- Modular Django apps
- `requirements.txt`, `README.md`, and `.gitignore`

## Getting Started

**Requirements:** Python 3.10 or newer.

1. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   ```

   Windows (PowerShell):

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

   macOS / Linux:

   ```bash
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Optionally create a local `.env` from `.env.example` and adjust the values. Local development works without a `.env` file; `DJANGO_DEBUG` defaults to `true` and a development-only secret key is used.

4. Apply database migrations:

   ```bash
   python manage.py migrate
   ```

5. Start the development server:

   ```bash
   python manage.py runserver
   ```

   Visit `http://127.0.0.1:8000/` for the temporary landing page, `http://127.0.0.1:8000/healthz/` for the health check, or `http://127.0.0.1:8000/admin/` for the Django admin. Create an admin account with `python manage.py createsuperuser`.

6. Run the test suite:

   ```bash
   python manage.py test
   ```

### Managing the Catalog

Instructors and courses are managed at `http://127.0.0.1:8000/admin/`.

1. Apply migrations (`python manage.py migrate`) and create an admin account (`python manage.py createsuperuser`) if you have not done so already.
2. Under **Instructors**, add each instructor with a name, role, optional bio, and optional avatar.
3. Under **Courses**, add a course:
   - Enter a title and leave the slug blank to generate a unique one automatically.
   - Pick an instructor, write a short description and full description.
   - Upload an optional 16:9 cover image, set the price in USD, and choose a level.
   - Leave the status as **Draft** while preparing the course, or set it to **Published** to make it available to the public catalog.
4. On the course list you can change status directly in the table or use the **Publish selected courses** / **Move selected courses back to draft** actions for multiple courses at once.

### Project Structure

```text
config/      Django project settings and root URL configuration
core/        Shared pages and the health-check endpoint
accounts/    Custom user model and authentication (expanded in Phase 4)
courses/     Instructor and course catalog models, admin, and tests
learning/    Enrollment and protected lesson delivery (implemented in Phases 4-5)
```

## Roadmap

- [x] **Phase 0 — Planning:** Capture requirements, roadmap, and repository setup
- [x] **Phase 1 — Foundation:** Initialize the Django project, modular app structure, settings, `requirements.txt`, `.gitignore`, and base test setup
- [x] **Phase 2 — Course Catalog:** Implement course models, cover images, instructor info, draft/published states, migrations, admin configuration, and model tests
- [ ] **Phase 3 — Public Website:** Build the homepage, course listing, course detail pages, shared layout, and responsive styling
- [ ] **Phase 4 — Accounts and Enrollment:** Add registration/login/logout, enrollment flows, and the **My Courses** page
- [ ] **Phase 5 — Protected Lessons:** Add lesson management and enrollment-protected video streaming with sensible anti-download safeguards
- [ ] **Phase 6 — Admin Polish and Demo Content:** Refine admin workflows and provide an easy way to create sample courses and lessons locally
- [ ] **Phase 7 — QA and Handover:** Expand tests, verify the full flow on localhost, and document how to run the site and add courses/lessons

## Local Development Target

The finished project should run locally with:

```bash
python manage.py runserver
```

Production deployment is intentionally out of scope for this first version.

## Development Workflow

- Work only inside this repository.
- Use the `Michaeldjangoer` GitHub account for all commits and pushes.
- Keep changes small and focused, with a clear commit after every meaningful change.
- Push each commit to `Michaeldjangoer/game-course-website` on `main`.
