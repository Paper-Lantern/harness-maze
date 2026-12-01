# Architecture

Storefront (`web/`) calls the API (`api/`). The API owns the database. The nightly job (`jobs/sync.js`)
pulls stock from the supplier feed and writes it straight to the database.
