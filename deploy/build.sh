#!/usr/bin/env bash
# Exit immediately on failure
set -o errexit

echo "==> Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements/prod.txt

echo "==> Collecting static files..."
python manage.py collectstatic --no-input

echo "==> Running database migrations..."
python manage.py migrate --no-input

echo "==> Seeding initial roles and demo accounts..."
python manage.py seed_data --with-demo-users

echo "==> Build complete!"
