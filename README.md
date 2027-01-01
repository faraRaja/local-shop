# Local Shop

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

A small full-stack shop: accounts, items, cart, checkout and orders. The backend is
Python, the frontend is Node.js and plain JavaScript, and neither needs any
third-party packages.

![Items page with search, prices and add to cart](docs/items.jpg)

| Orders | On a phone |
|---|---|
| ![Orders page showing payment status](docs/orders.jpg) | ![Cart and checkout on a phone](docs/mobile.jpg) |

## Run it

With Docker:

```bash
docker compose up --build
```

Or with Node.js 18+ and Python 3:

```bash
node server.js
```

Then open http://localhost:3000 and create an account.

## What it does

- **Accounts:** sign up, log in, forgot and reset password
- **Items:** create, view by ID, search, update, delete
- **Cart and checkout:** cash on delivery, or a simulated bank payment link
- **Orders:** history with live payment status; a declined payment refills the cart

## How it fits together

```
Browser -> Node.js server -> Python JSON API -> SQLite
              (pages)         auth, items, orders, checkout
```

| File | Role |
|---|---|
| `auth.py`, `items.py`, `orders.py`, `checkout.py` | The services |
| `api.py` | JSON API and login sessions |
| `server.js`, `public/` | Website |
| `compose.yaml`, `*.Dockerfile` | Docker setup |
| `.github/workflows/ci.yml` | Tests, image builds, and optional push to AWS |
| `aws/` | CloudFormation template that connects GitHub to Amazon ECR |

## Design choices

- Passwords are stored as salted PBKDF2 hashes. Reset codes are stored hashed,
  expire after 15 minutes and work once. A reset logs the user out everywhere.
- Checkout is one database transaction, so a cart can't be ordered twice.
- Orders keep the prices from when they were placed.
- Prices are whole cents, which avoids rounding errors.
- GitHub signs in to AWS with short-lived OIDC tokens, so no AWS keys are stored.

## Tests

```bash
python3 -m unittest
```

## Workflow

Changes follow Git Flow: feature branches go into `develop`, and releases go into
`main`, each through a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Known limits

This is a demo for running locally. There is no admin role, login rate limiting,
real email or real payment provider. Password reset codes are printed in the
server's terminal.
