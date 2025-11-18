import os
from datetime import date, timedelta
import hashlib

import pandas as pd
import streamlit as st

USERS_FILE = "users.csv"


# ==========================
# User / Auth Handling
# ==========================

def ensure_users_file():
    """Ensure the users CSV exists."""
    if not os.path.exists(USERS_FILE):
        df = pd.DataFrame(columns=["username", "password_hash"])
        df.to_csv(USERS_FILE, index=False)


def load_users():
    ensure_users_file()
    return pd.read_csv(USERS_FILE)


def save_users(df):
    df.to_csv(USERS_FILE, index=False)


def hash_password(password: str) -> str:
    """Return a SHA256 hash of the password."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def register_user(username: str, password: str):
    """Register a new user if username not taken."""
    username = username.strip()
    if not username or not password:
        return False, "Username and password cannot be empty."

    users = load_users()
    if username in users["username"].values:
        return False, "Username already exists. Please choose another."

    new_row = {
        "username": username,
        "password_hash": hash_password(password),
    }
    users = pd.concat([users, pd.DataFrame([new_row])], ignore_index=True)
    save_users(users)
    return True, "Account created successfully! You can now log in."


def check_login(username: str, password: str) -> bool:
    """Validate username + password."""
    users = load_users()
    subset = users[users["username"] == username]
    if subset.empty:
        return False
    stored_hash = subset.iloc[0]["password_hash"]
    return stored_hash == hash_password(password)


def get_expenses_file() -> str:
    """Return the expenses file path for the current user."""
    user = st.session_state.get("user")
    if not user:
        # Fallback – should not really happen once logged in
        return "expenses.csv"
    safe_user = "".join(c for c in user if c.isalnum() or c in ("_", "-"))
    return f"expenses_{safe_user}.csv"


# ==========================
# Data / File Handling
# ==========================

def load_expenses():
    """Load expenses from CSV into a DataFrame for the logged-in user."""
    csv_file = get_expenses_file()
    if not os.path.exists(csv_file):
        df = pd.DataFrame(columns=["date", "category", "description", "amount"])
        df.to_csv(csv_file, index=False)
        return df

    df = pd.read_csv(csv_file)

    if not df.empty:
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    return df


def save_expenses(df):
    """Save DataFrame back to CSV for the logged-in user."""
    csv_file = get_expenses_file()
    df.to_csv(csv_file, index=False)


def add_expense(expense_date, category, description, amount):
    """Append a new expense to the CSV for the logged-in user."""
    df = load_expenses()
    new_row = {
        "date": expense_date,
        "category": category,
        "description": description,
        "amount": amount,
    }
    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    save_expenses(df)


def filter_last_7_days(df):
    """Return expenses from the last 7 days (including today)."""
    if df.empty:
        return df

    today = date.today()
    start = today - timedelta(days=6)
    mask = (df["date"] >= start) & (df["date"] <= today)
    return df.loc[mask]


# ==========================
# UI: Auth Page
# ==========================

def auth_page():
    st.title("🔐 Student Budget Tracker - Login / Register")

    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        st.subheader("Login to your account")
        username = st.text_input("Username", key="login_username")
        password = st.text_input("Password", type="password", key="login_password")
        if st.button("Login"):
            if check_login(username.strip(), password):
                st.session_state["user"] = username.strip()
                st.success("Logged in successfully!")
                st.rerun()
            else:
                st.error("Invalid username or password.")

    with tab_register:
        st.subheader("Create a new account")
        new_username = st.text_input("New Username", key="register_username")
        new_password = st.text_input("New Password", type="password", key="register_password")
        confirm_password = st.text_input("Confirm Password", type="password", key="register_confirm")

        if st.button("Register"):
            if new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                ok, msg = register_user(new_username, new_password)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)


# ==========================
# UI Pages (App)
# ==========================

def page_add_expense():
    st.header("💸 Add New Expense")

    with st.form("add_expense_form"):
        col1, col2 = st.columns(2)

        with col1:
            expense_date = st.date_input("Date", value=date.today())

        with col2:
            category = st.text_input("Category (e.g. Food, Rent, Uber)")

        description = st.text_input("Description (optional)")
        amount = st.number_input("Amount ($)", min_value=0.01, step=0.01, format="%.2f")

        submitted = st.form_submit_button("Save Expense")

        if submitted:
            if category.strip() == "":
                st.error("Category cannot be empty.")
            else:
                add_expense(expense_date, category.strip(), description.strip(), amount)
                st.success("Expense saved successfully!")


def page_weekly_summary():
    st.header("📊 Weekly Summary (Last 7 Days)")

    df = load_expenses()
    if df.empty:
        st.info("No expenses recorded yet.")
        return

    week_df = filter_last_7_days(df)
    if week_df.empty:
        st.info("No expenses in the last 7 days.")
        return

    total_spent = week_df["amount"].sum()
    st.subheader(f"Total spent (last 7 days): **${total_spent:.2f}**")

    # Breakdown by category
    by_category = week_df.groupby("category")["amount"].sum().sort_values(ascending=False)

    st.subheader("Spending by Category")
    st.bar_chart(by_category)

    st.subheader("Saving Opportunities")
    top_categories = by_category.head(3)
    if top_categories.empty:
        st.write("Not enough data yet.")
    else:
        for cat, amt in top_categories.items():
            st.write(f"- Consider reducing spending on **{cat}** (spent **${amt:.2f}** this week).")

    with st.expander("Show raw weekly data"):
        st.dataframe(week_df.sort_values("date", ascending=False))


def page_all_expenses():
    st.header("📚 All Expenses")

    df_all = load_expenses()
    if df_all.empty:
        st.info("No expenses recorded yet.")
        return

    # Sort newest first
    df_all = df_all.sort_values("date", ascending=False).reset_index(drop=True)

    st.subheader("Filters")
    categories = ["All"] + sorted(df_all["category"].dropna().unique().tolist())
    selected_cat = st.selectbox("Category", categories)

    if selected_cat != "All":
        mask = df_all["category"] == selected_cat
        df_filtered = df_all[mask].copy()
    else:
        df_filtered = df_all.copy()

    # Keep track of original index so we can delete correctly
    df_filtered = df_filtered.reset_index()  # 'index' column is original row
    df_filtered = df_filtered.rename(columns={"index": "row_id"})

    st.subheader("Expenses Table")
    st.dataframe(df_filtered)

    total = df_filtered["amount"].sum()
    st.write(f"**Total shown: ${total:.2f}**")

    # ========== Delete Expense Feature ==========
    if not df_filtered.empty:
        st.subheader("🗑 Delete an Expense")
        row_ids = df_filtered["row_id"].tolist()
        row_to_delete = st.selectbox("Select a row ID to delete", row_ids)

        if st.button("Delete Selected Expense"):
            df_new = df_all.drop(index=row_to_delete).reset_index(drop=True)
            save_expenses(df_new)
            st.success("Expense deleted successfully.")
            st.rerun()


# ==========================
# Main App
# ==========================

def main():
    st.set_page_config(
        page_title="Student Budget Tracker",
        page_icon="💰",
        layout="centered",
    )

    # If not logged in, show auth page
    if "user" not in st.session_state or not st.session_state["user"]:
        auth_page()
        return

    # Sidebar with user + logout
    st.sidebar.title("Student Budget Tracker")
    st.sidebar.write(f"Logged in as: **{st.session_state['user']}**")
    if st.sidebar.button("Logout"):
        st.session_state["user"] = None
        st.rerun()

    page = st.sidebar.radio(
        "Navigate",
        ["Add Expense", "Weekly Summary", "All Expenses"],
        index=0,
    )

    st.sidebar.markdown("---")
    st.sidebar.caption("Each account has its own private expense data.")

    if page == "Add Expense":
        page_add_expense()
    elif page == "Weekly Summary":
        page_weekly_summary()
    elif page == "All Expenses":
        page_all_expenses()


if __name__ == "__main__":
    main()
