# Antique AgriLink

A beginner-friendly community agricultural marketplace prototype for Antique, Philippines.

## Features
- Farmer and buyer registration/login
- Marketplace with search, category and municipality filters
- Farmer product CRUD (create, read, update, delete)
- Shopping cart and checkout (order request only; no online payment)
- Stock is reduced when an order is placed
- Farmer order management and status updates
- Buyer order history and order details
- SQLite database persistence
- DSTRU examples: List, Dictionary, and Queue (FIFO)

## Requirements
- Python 3.10 or newer
- Internet connection for the optional Google font; the website otherwise works without it

## Run on Windows
1. Extract the ZIP file.
2. Open the `Antique_AgriLink` folder.
3. Open Command Prompt or the VS Code terminal in that folder.
4. Create a virtual environment (recommended):
   `py -m venv venv`
5. Activate it:
   `venv\Scripts\activate`
6. Install dependencies:
   `pip install -r requirements.txt`
7. Start the website:
   `python app.py`
8. Open `http://127.0.0.1:5000` in your browser.

The SQLite database `agrilink.db` is automatically created on first run.

## Demo account
- Role: Farmer
- Email: `farmer@agrilink.local`
- Password: `demo123`

You can also register a new buyer account to test cart and checkout.

## How to test
1. Open the marketplace and browse the sample products.
2. Log in using the demo farmer account.
3. Add a product, edit its price or stock, and delete a test product.
4. Register a separate buyer account.
5. Log in as the buyer, add products to the cart, update quantities, and place an order.
6. Log back in as the farmer to view the order queue and update the order status.
7. Log in as the buyer again to view the updated order status.

## DSTRU implementation
- **List:** `product_list` in the marketplace route holds product records retrieved from SQLite for display.
- **Dictionary:** Each product record is converted to a Python dictionary using `dict(row)`. The cart is also stored as a session dictionary mapping product IDs to quantities.
- **Queue:** `deque` named `pending_order_queue` holds pending farmer orders in FIFO order (oldest first).
- **Persistent storage:** SQLite stores users, products, orders, and order items.
- **CRUD:** Product create/read/update/delete and order status update are implemented.

## Important notes
- This is a classroom/community prototype, not a production marketplace.
- There is no online payment gateway. Buyers and farmers should confirm price, availability, pickup/delivery, and payment directly.
- Sample products and prices are demonstration data, not verified live market prices.
- The app is intended for local testing. Before public deployment, change `SECRET_KEY`, add CSRF protection, HTTPS, stronger validation, privacy notices, backups, and moderation/reporting procedures.
- A registered user chooses their account type. For a real community launch, farmer identities and listings should be verified by an authorized local organization.

## Added marketplace features

- **Product photo upload:** Farmers can attach JPG, JPEG, PNG, GIF, or WEBP photos when adding or editing a product. Uploaded files are stored in `static/uploads/`.
- **Farmer profile details:** The farmer dashboard displays the signed-in farmer's name, contact number, email, and municipality. Product cards also show the seller's name, municipality, and phone contact.
- **Automatic stock availability:** Products with stock above zero are marked **In stock**. When checkout reduces inventory to zero, the product is automatically shown as **Out of stock** and buyers cannot add it to their cart. Farmers can update the stock to make it available again.

The database setup includes a small migration that adds the product image filename field to an existing `agrilink.db` database automatically when the app starts.
