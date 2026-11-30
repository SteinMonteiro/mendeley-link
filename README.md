# mendeley-link
View and bulk download PDFs from Mendeley by collection and group. 

## Development setup

Create and activate a virtual environment, then install the dependencies:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `DJANGO_SECRET_KEY` in `.env` to a unique secret (generate one with
`python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`).
Fill in the Mendeley credentials when available. Then initialize the database and
start the development server:

```sh
python manage.py migrate
python manage.py runserver
```

The example enables debug mode for local development; disable it for deployment.
