# Game Course Website

A clean, modern website for selling online game development courses, with a focus on Unreal Engine. Built from scratch with Django 5.x, designed to run locally with `python manage.py runserver`.

> **Status:** Phase 7 (QA and Handover) is complete. The public site runs locally under the **Levelcraft** brand with a homepage, course catalog, course detail pages with curricula, and a custom 404 page. Learners can register, sign in, enroll in published courses, and watch published lessons in a browser player that streams video only to enrolled accounts. A branded Django admin covers courses, lessons, enrollments, and users, and `python manage.py seed_demo` fills a local database with original demo courses and lesson videos. The automated suite has 233 tests, the full learner and admin journeys were checked in a real browser at desktop and mobile widths, and the setup, management, testing, and troubleshooting notes below cover handover.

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
- Admin workflow links between related instructors, courses, lessons, enrollments, and learners
- One-command demo catalog for local exploration

### 6. Tests and Documentation
- Basic automated tests for models, views, permissions, and enrollment access
- Clear setup and usage instructions in the README

## Technical Stack

- Python
- Django 5.x
- Pillow for image handling and procedural demo clip frames
- Optional ffmpeg (through `imageio-ffmpeg` or a system install) only when regenerating demo clips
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

   Visit `http://127.0.0.1:8000/` for the homepage, `http://127.0.0.1:8000/courses/` for the course catalog, `http://127.0.0.1:8000/healthz/` for the health check, or `http://127.0.0.1:8000/admin/` for the Django admin. Create an admin account with `python manage.py createsuperuser`.

6. Run the test suite:

   ```bash
   python manage.py test
   ```

   The suite runs 233 tests across models, forms, views, admin workflows, enrollment, signed streaming, demo seeding, committed demo clips, the custom 404 page, and end-to-end learner and admin journeys. See [Testing and Handover](#testing-and-handover) for the manual localhost checklist.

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
5. Under **Lessons**, add the videos for a course:
   - Pick the course, enter a title (the slug is suggested from the title and can be edited), and optionally add a one-line summary and longer lesson notes.
   - Set the position so lessons appear in the order you want, and enter the video length in seconds for display in the curriculum.
   - Upload an MP4, M4V, WebM, or MOV file. MP4 (H.264) or WebM play in every current browser. Files are saved with a random name under `private_media/`, which is not served as a public URL and is ignored by git.
   - Leave **Published** unchecked while a lesson is still being prepared. The lesson list lets you edit position and published state inline, and offers **Publish selected lessons** / **Move selected lessons back to draft** actions.

Admin shortcuts:

- The **Courses** list shows lesson counts such as "2 of 3 published" that link to the lesson list filtered to that course. A course with no lessons shows **Add first lesson** instead.
- A course edit page has a **Lessons** panel that summarises the lesson counts and links to **Manage lessons** and **Add a lesson**. Following **Add a lesson** preselects the course and suggests the next free position.
- The **Lessons** and **Enrollments** lists link each course title to its course edit page.
- The **Instructors** list links each course count to that instructor's filtered course list, and the **Users** list links each enrollment count to that learner's filtered enrollment list.
- The admin is branded as Levelcraft and uses the site favicon.

### Demo Content

`python manage.py seed_demo` fills the local database with an original demo catalog so you can explore the site without building courses by hand. Run it after `python manage.py migrate`:

```bash
python manage.py seed_demo
```

It creates:

- Two instructors, Maya Chen and Daniel Okafor. Existing instructor profiles with the same name are reused without overwriting their role or bio.
- Three published courses (**Unreal Engine 5: Blockout Foundations**, **Unreal Engine 5: Lighting and Atmosphere**, and **Blueprints for Unreal Engine: Core Systems**) and one draft course (**Unreal Engine 5: Packaging and Release**), with nine published lessons and one draft lesson.
- A demo learner account, `demo_learner` with password `Levelcraft-Demo-01`, enrolled in the three published courses. Sign in at `/accounts/login/` to open **My Courses** and play the lessons.

The command is safe to run again: it refreshes the demo entries instead of creating duplicates and restores a lesson video file if it has gone missing. Use `python manage.py seed_demo --reset` to remove and recreate the demo courses, lessons, video files, and demo learner. Hand-made courses, other learners, and instructors who still have other courses are kept.

The three demo lesson clips live in `demo_assets/` and are committed to the repository. They are original procedural motion graphics (not stock footage) of about 120 KB each, and the seed command copies them into private `private_media/` storage. Seeding works without ffmpeg. To regenerate or tweak the clips, install Pillow (already in `requirements.txt`) plus either `python -m pip install imageio-ffmpeg` or a system ffmpeg on your PATH, then run:

```bash
python scripts/generate_demo_video.py --force
```

Use `--only blockout` to rebuild a single clip. After regenerating clips, run `python manage.py seed_demo --reset` to recreate the demo lessons with the new videos.

### Public Website

The public site uses the working brand name **Levelcraft**, configured through `SITE_NAME` and `SITE_DESCRIPTION` in `config/settings.py` and exposed to templates by `core.context_processors.site`.

| URL | Page |
| --- | --- |
| `/` | Homepage: hero, how courses work, up to six recently published courses, FAQ, and a closing call to action |
| `/courses/` | Full catalog of published courses, with an empty state when nothing is published yet |
| `/courses/<slug>/` | Course detail page with breadcrumb, cover, description, curriculum, instructor, enrollment panel, and related courses |
| Any unpublished or unknown course URL | Custom 404 page |

Behavior worth knowing:

- Only courses with status **Published** appear on the homepage, catalog, detail pages, and related-course lists. Draft courses return a 404 on their detail URL.
- Courses without an uploaded cover image use a branded inline SVG fallback cover instead of a broken image.
- The enrollment panel on a course detail page adapts to the visitor: signed-out visitors see **Sign in to enroll** and a link to create an account, signed-in learners see the enrollment button, and enrolled learners see their enrolled state plus a **Start learning** button when the course has published lessons.
- When a course has published lessons, its detail page lists them as a numbered curriculum with summaries and lengths. Lesson titles are plain text until the learner enrolls, and draft lessons are never shown.
- The shared layout lives in `templates/base.html` with a skip link, sticky desktop header, mobile-friendly navigation, flash messages, and footer trademark notice. The header shows **Sign in** / **Create account** to visitors and **My Courses** / **Sign out** to signed-in learners.

Design system:

- Fonts are self-hosted from `static/fonts/`: **Bricolage Grotesque** for display type and **Manrope** for body copy, both under the SIL Open Font License (license files are stored beside the font files).
- CSS is organized as `static/css/base.css` (tokens, reset, layout, header, footer, buttons, flash messages), `static/css/courses.css` (cards, covers, catalog, detail pages, course curriculum), `static/css/home.css` (homepage sections and the animated viewport illustration), `static/css/accounts.css` (sign-in and registration pages and form fields), and `static/css/learning.css` (My Courses, the lesson player, and lesson navigation).
- Motion respects `prefers-reduced-motion`, and the layout is checked for horizontal overflow from 320 px upward.

### Accounts and Enrollment

Enrollment is purchase-free: a learner creates an account, opens a published course, and enrolls with one click.

| URL | Page |
| --- | --- |
| `/accounts/register/` | Create an account with username, email, and password; signs the learner in automatically |
| `/accounts/login/` | Sign in with username and password; returns to the course page when the learner arrived from one |
| `/accounts/logout/` | Sign out (POST only, triggered by the header **Sign out** button) |
| `/learning/my-courses/` | **My Courses**: the signed-in learner's enrolled, still-published courses, with an empty state when there are none |
| `/learning/enroll/<course-slug>/` | Enroll the signed-in learner in a published course (POST only, one-click from the course page) |

Behavior worth knowing:

- Email addresses are stored lowercase and must be unique regardless of case; usernames are unique regardless of case through Django's built-in form validation.
- Enrollment is idempotent: submitting the enroll form again keeps a single enrollment and shows an "already enrolled" message instead of creating a duplicate.
- Draft courses cannot be enrolled in (the enroll endpoint returns 404), and courses moved back to draft disappear from **My Courses** while keeping their enrollment record.
- Enrollment and **My Courses** require a signed-in account; signed-out visitors are sent to the sign-in page and returned to where they were headed afterward. Only local `next` URLs are honored, so the redirect cannot be pointed at another site.
- Enrollments can be reviewed and removed in the Django admin under **Enrollments**.

### Protected Lessons

Published lessons can be watched only by signed-in learners who are enrolled in the lesson's course. The **Start learning** button on an enrolled course page opens the first lesson; every lesson page links to the next and previous lessons and lists the rest of the course in a sidebar.

| URL | Page |
| --- | --- |
| `/learning/courses/<course-slug>/lessons/<lesson-slug>/` | Lesson player: the video, lesson notes, previous/next navigation, and the course lesson list |
| `/learning/courses/<course-slug>/lessons/<lesson-slug>/stream/?token=...` | Streams the lesson video after checks (not a public file URL) |

How playback is protected:

- **Private storage.** Videos are written to `private_media/` (configured by `PRIVATE_MEDIA_ROOT`), outside the public `media/` folder. There is no URL that maps directly to a video file. The folder is created on first upload and listed in `.gitignore`.
- **Signed, short-lived playback links.** Each lesson page generates a timestamped token tied to the signed-in learner and that lesson (`learning/streaming.py`). Links expire after `LESSON_STREAM_TOKEN_MAX_AGE` (6 hours by default) and are rejected if they are altered or used by another account or for another lesson.
- **Checks on every request.** The stream endpoint re-checks that the learner is signed in, that the token matches the account and lesson, that the course and lesson are published, and that an enrollment exists. Failures return a plain 403 response without redirecting; unknown or draft lessons return 404.
- **Streaming without a download link.** The endpoint supports single byte-range requests so the browser can start playback quickly and seek within the video. Responses are marked `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`, and `Content-Disposition: inline` with a neutral filename. The player hides the download and remote-playback controls and blocks the right-click menu.
- **Practical limit.** These measures stop casual link sharing and obvious downloading. No browser-based playback system is DRM-proof: anything a browser can play can still be captured by a determined user with screen recording or developer tools. Stronger protection needs a commercial DRM service, which is outside the scope of this local project.

### Testing and Handover

Automated checks:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The test suite uses a throwaway test database and a temporary private media folder, so running it does not touch `db.sqlite3` or `private_media/`.

For a manual pass, run `python manage.py migrate`, `python manage.py seed_demo`, and `python manage.py runserver`, then open `http://127.0.0.1:8000/`:

1. **Public pages:** browse `/`, `/courses/`, and a published course. Confirm the draft demo course (**Unreal Engine 5: Packaging and Release**) is not listed and its detail URL shows the custom 404 page.
2. **Learner journey:** create a new account from a course page, enroll, open the first lesson, play and seek the video, follow **Next lesson**, check **My Courses**, sign out, and sign back in. Confirm lesson URLs redirect to sign-in while signed out and draft lessons stay hidden.
3. **Admin journey:** sign in at `/admin/`, check the branded header and the **Courses**, **Lessons**, and **Enrollments** shortcuts, then add a course and an uploaded lesson. Publish both and confirm they appear in the catalog and play for an enrolled learner.
4. **Responsive check:** at desktop width and at 390 px and 320 px, confirm there is no horizontal page overflow or scrolling in the header navigation, and no browser console errors. The browser player was verified with the committed H.264 demo clips.

Troubleshooting:

- **`no such table` errors:** run `python manage.py migrate`.
- **Empty catalog:** run `python manage.py seed_demo`, or publish a course in the admin.
- **Demo lesson video missing:** run `python manage.py seed_demo` to restore missing demo clips. Hand-made lesson videos live in `private_media/` and are not tracked by git, so re-upload them if that folder is removed.
- **No admin login:** create an account with `python manage.py createsuperuser`.
- **Uploaded video will not play:** use an MP4 with H.264 video or a WebM file. Some browsers reject other codecs or containers.
- **Demo clip regeneration reports missing ffmpeg:** install it with `python -m pip install imageio-ffmpeg` or put ffmpeg on your PATH. Seeding the demo does not need ffmpeg.
- **Port 8000 is already in use:** run `python manage.py runserver 8001` and open `http://127.0.0.1:8001/`.

### Project Structure

```text
config/      Django project settings and root URL configuration
core/        Homepage, shared context processor, and health-check endpoint
accounts/    Custom user model, registration/sign-in/sign-out views, forms, templates, and tests
courses/     Instructor/course models, admin, public views, template tags, templates, and tests
learning/    Enrollment and Lesson models, private lesson storage, signed streaming, admin, demo seeding, views, templates, and tests
templates/   Shared base layout, custom 404 page, and admin base override for branding
static/      Base/page CSS, self-hosted fonts and licenses, and favicon
demo_assets/ Three original demo lesson clips (about 120 KB each) copied into private storage by seed_demo
scripts/     Demo video generator (developer tool, not loaded by the running site)
```

## Roadmap

- [x] **Phase 0 - Planning:** Capture requirements, roadmap, and repository setup
- [x] **Phase 1 - Foundation:** Initialize the Django project, modular app structure, settings, `requirements.txt`, `.gitignore`, and base test setup
- [x] **Phase 2 - Course Catalog:** Implement course models, cover images, instructor info, draft/published states, migrations, admin configuration, and model tests
- [x] **Phase 3 - Public Website:** Build the homepage, course listing, course detail pages, shared layout, and responsive styling
- [x] **Phase 4 - Accounts and Enrollment:** Add registration/login/logout, enrollment flows, and the **My Courses** page
- [x] **Phase 5 - Protected Lessons:** Add lesson management and enrollment-protected video streaming with sensible anti-download safeguards
- [x] **Phase 6 - Admin Polish and Demo Content:** Refine admin workflows and provide an easy way to create sample courses and lessons locally
- [x] **Phase 7 - QA and Handover:** Expand tests, verify the full flow on localhost, and document how to run the site and add courses/lessons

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
