"""sahibpreets calc for a startup business with all phase functions."""

from __future__ import annotations

import ast
import csv
import hashlib
import hmac
import logging
import math
import numbers
import os
import re
import secrets
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Tuple, cast

# the DB features will raise on use.
bcrypt: Any = None
mysql: Any = None
try:
    import bcrypt as _bcrypt
    import mysql.connector as _mysql
    bcrypt = _bcrypt
    mysql = _mysql
except Exception:
    bcrypt = None
    mysql = None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("calculator")

# --- Constants --------------------------------------------------------------
ERR_DIV_ZERO = "Division by 0"
ERR_INVALID = "Invalid number"
ERR_MISSING = "Missing input"
ERR_PCT_BASE_ZERO = "Percentage change undefined: base is zero"
ERR_TAN_UNDEF = "tangent undefined for this angle"
ERR_SQRT_NEG = "Square root of negative number"

USER_DB = "users.txt"
LOG_DIR = "logs"

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASS"),
    "database": os.getenv("DB_NAME", "calculator_app"),
}


# --- Database helper -------------------------------------------------------


class Database:
    """Simple wrapper for MySQL operations used by the calculator."""

    def __init__(self, host: str, user: str, password: str, database: str) -> None:
        self.config = {
            "host": host,
            "user": user,
            "password": password,
            "database": database,
            "autocommit": True,
        }
        
        self.conn: Any = None

    def connect(self) -> None:
        """Open connection if not already connected."""
        if self.conn and getattr(self.conn, "is_connected", lambda: False)():
            return
        if mysql is None:
            raise RuntimeError("mysql.connector not available")
        
        self.conn = mysql.connect(**self.config)

    def close(self) -> None:
        """Close connection if open."""
        if self.conn and getattr(self.conn, "is_connected", lambda: False)():
            self.conn.close()
            self.conn = None

    def create_user(self, username: str, password: str) -> int:
        """Create a user and return the new id."""
        self.connect()
        if bcrypt is None:
            raise RuntimeError("bcrypt not available")
        hashed_pw = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        sql = "INSERT INTO users (username, password_hash) VALUES (%s, %s)"
        cur = self.conn.cursor()
        try:
            cur.execute(sql, (username, hashed_pw))
            # Ensure an int is returned for type checkers
            return int(cur.lastrowid)
        finally:
            cur.close()

    def authenticate(self, username: str, password: str) -> Optional[int]:
        """Return user id if credentials match, otherwise None."""
        self.connect()
        cur = self.conn.cursor()
        try:
            cur.execute(
                "SELECT id, password_hash FROM users WHERE username = %s", (username,)
            )
            row = cur.fetchone()
            if not row:
                return None
            user_id, pw_hash = row
            
            if isinstance(pw_hash, (bytes, bytearray)):
                pw_hash_bytes = bytes(pw_hash)
            else:
                pw_hash_bytes = str(pw_hash).encode()
            if bcrypt and bcrypt.checkpw(password.encode(), pw_hash_bytes):
                return int(user_id)
            return None
        finally:
            cur.close()

    def get_user_id(self, username: str) -> Optional[int]:
        """Return the numeric id for username, or None if not found."""
        self.connect()
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT id FROM users WHERE username = %s", (username,))
            row = cur.fetchone()
            if not row:
                return None
            return int(row[0])
        finally:
            cur.close()

    def log_calculation(
        self, user_id: int, expression: str, result: str, notes: Optional[str] = None
    ) -> None:
        """Insert a calculation log row."""
        self.connect()
        cur = self.conn.cursor()
        try:
            cur.execute(
                "INSERT INTO calculation_logs (user_id, expression, result, notes) "
                "VALUES (%s, %s, %s, %s)",
                (user_id, expression, str(result), notes),
            )
        finally:
            cur.close()

    def fetch_recent_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return recent calculation logs joined to usernames as a list of dicts."""
        self.connect()
        cur = self.conn.cursor(dictionary=True)
        try:
            cur.execute(
                "SELECT cl.id, u.username, cl.expression, cl.result, cl.notes, cl.created_at "
                "FROM calculation_logs cl LEFT JOIN users u ON u.id = cl.user_id "
                "ORDER BY cl.created_at DESC LIMIT %s",
                (limit,),
            )
            rows = cur.fetchall()
            
            return cast(List[Dict[str, Any]], rows) if rows is not None else []
        finally:
            cur.close()



app_db = Database(**DB_CONFIG)


# --- Calculator ------------------------------------------------------------


class Calculator:
    """Small calculator with basic and some advanced functions."""

    def __init__(self) -> None:
        self.degrees = True

    # Basic arithmetic
    def add(self, a: float, b: float) -> float:
        return a + b

    def sub(self, a: float, b: float) -> float:
        return a - b

    def mul(self, a: float, b: float) -> float:
        return a * b

    def div(self, a: float, b: float) -> float:
        if b == 0:
            raise ZeroDivisionError(ERR_DIV_ZERO)
        return a / b

    # Percentage
    def percent_of(self, a: float, b: float) -> float:
        return (a * b) / 100.0

    def percent_change(self, a: float, b: float) -> float:
        if a == 0:
            raise ZeroDivisionError(ERR_PCT_BASE_ZERO)
        return ((b - a) / a) * 100.0

    # Advanced math
    def power(self, a: float, b: float) -> float:
        return a ** b

    def sqrt(self, a: float) -> float:
        if a < 0:
            raise ValueError(ERR_SQRT_NEG)
        return math.sqrt(a)

    def ln(self, a: float) -> float:
        if a <= 0:
            raise ValueError("Log undefined for non-positive values")
        return math.log(a)

    def log10(self, a: float) -> float:
        if a <= 0:
            raise ValueError("Log undefined for non-positive values")
        return math.log10(a)

    # Trig helpers
    def _angle_to_radians(self, angle: float) -> float:
        return math.radians(angle) if self.degrees else angle

    def sin(self, angle: float) -> float:
        return math.sin(self._angle_to_radians(angle))

    def cos(self, angle: float) -> float:
        return math.cos(self._angle_to_radians(angle))

    def tan(self, angle: float) -> float:
        rad = self._angle_to_radians(angle)
        if abs(math.cos(rad)) < 1e-12:
            raise ValueError(ERR_TAN_UNDEF)
        return math.tan(rad)


# --- Utilities -------------------------------------------------------------


def is_number(s: str) -> bool:
    """Return True if the string converts to float."""
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def get_input(prompt: str) -> Optional[float]:
    """Prompt for a single numeric value or 'quit'. Raise ValueError on bad input."""
    raw = input(prompt).strip()
    if raw.lower() == "quit":
        return None
    if raw == "":
        raise ValueError(ERR_MISSING)
    if not is_number(raw):
        raise ValueError(ERR_INVALID)
    return float(raw)


def fmt(value: float) -> str:
    """Format number to two decimal places for display."""
    return f"{value:.2f}"


def _preprocess(expr: str) -> str:
    """Allow forms like sin30 -> sin(30) and basic word replacements."""
    text = expr.strip()
    text = text.replace("plus", "+").replace("minus", "-")
    text = text.replace("times", "*").replace("x", "*")
    text = text.replace("^", "**")
    funcs = ("sin", "cos", "tan", "sqrt", "ln", "log10", "pow")
    for fn in funcs:
        pattern = rf"\b{fn}\s*([+-]?\d+(\.\d+)?)\b"
        repl = rf"{fn}(\1)"
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    return text


def safe_getpass(prompt: str) -> str:
    """Visible input for Thonny and simple terminals."""
    return input(prompt)


def is_valid_username(uname: str) -> bool:
    """Return True if username is acceptable (no colon, no newline, non-empty)."""
    if not uname or ":" in uname or "\n" in uname or "\r" in uname:
        return False
    return True


# --- Expression evaluator --------------------------------------------------


def evaluate_expression(expr: str, calc: Calculator) -> float:
    """Evaluate simple numeric expression using Calculator methods."""
    expr = _preprocess(expr)
    allowed: Dict[str, Any] = {
        "sin": calc.sin,
        "cos": calc.cos,
        "tan": calc.tan,
        "sqrt": calc.sqrt,
        "ln": calc.ln,
        "log10": calc.log10,
        "pow": calc.power,
        "pi": math.pi,
        "e": math.e,
    }

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)

        if isinstance(node, ast.Constant):
            val = node.value
            if isinstance(val, numbers.Real):
                return float(val)
            if isinstance(val, complex):
                raise ValueError("Complex numbers not supported")
            raise ValueError("Invalid literal")

        if isinstance(node, ast.Num):  # older AST nodes
            val = node.n
            if isinstance(val, numbers.Real):
                return float(val)
            raise ValueError("Invalid literal")

        if isinstance(node, ast.BinOp):
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ZeroDivisionError(ERR_DIV_ZERO)
                return left / right
            if isinstance(node.op, ast.Pow):
                return left ** right
            raise ValueError("Unsupported binary operator")

        if isinstance(node, ast.UnaryOp):
            val = _eval(node.operand)
            if isinstance(node.op, ast.UAdd):
                return +val
            if isinstance(node.op, ast.USub):
                return -val
            raise ValueError("Unsupported unary operator")

        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise ValueError("Invalid function call")
            name = node.func.id
            if name not in allowed:
                raise ValueError(f"Function '{name}' not allowed")
            func = allowed[name]
            args = [_eval(a) for a in node.args]
            if callable(func):
                return func(*args)
            raise ValueError(f"Name '{name}' is not callable")

        if isinstance(node, ast.Name):
            if node.id in allowed:
                val = allowed[node.id]
                if isinstance(val, (int, float)):
                    return float(val)
                raise ValueError(f"Name '{node.id}' is not a number")
            raise ValueError(f"Name '{node.id}' not allowed")

        raise ValueError("Unsupported expression element")

    parsed = ast.parse(expr, mode="eval")
    result = _eval(parsed)
    if not isinstance(result, (int, float)):
        raise ValueError("Expression did not evaluate to a number")
    return float(result)


# --- User management -------------------------------------------------------


class UserManager:
    """Manage authorised users stored in a local file or in MySQL.

    If a Database instance is provided, authentication and user creation
    will prefer the database. The file-based store remains as a fallback
    for compatibility and offline use.
    """

    def __init__(self, db_path: str = USER_DB, db: Optional[Database] = None) -> None:
        self.db_path = db_path
        self.db = db
        self.ensure_user_db_exists()

    def ensure_user_db_exists(self) -> None:
        if not os.path.exists(self.db_path):
            with open(self.db_path, "w", encoding="utf-8") as fh:
                fh.write("")

    @staticmethod
    def hash_password(password: str, salt: bytes) -> str:
        h = hashlib.sha256()
        h.update(salt)
        h.update(password.encode("utf-8"))
        return h.hexdigest()

    def load_users(self) -> Dict[str, Tuple[bytes, str]]:
        users: Dict[str, Tuple[bytes, str]] = {}
        if not os.path.exists(self.db_path):
            return users
        with open(self.db_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                parts = line.split(":")
                if len(parts) != 3:
                    continue
                uname, salt_hex, digest = parts
                try:
                    salt = bytes.fromhex(salt_hex)
                except ValueError:
                    continue
                users[uname] = (salt, digest)
        return users

    def verify_user(self, username: str, password: str) -> bool:
        """Verify credentials using DB if available, otherwise file store."""
        if self.db is not None:
            try:
                user_id = self.db.authenticate(username, password)
                return user_id is not None
            except Exception:
                logger.exception("Database auth failed, falling back to file store")
        users = self.load_users()
        if username not in users:
            return False
        salt, digest = users[username]
        attempt = self.hash_password(password, salt)
        return hmac.compare_digest(attempt, digest)

    def add_user_replace(self, username: str, password: str) -> None:
        """Add or replace a user entry in the file and optionally in the DB."""
        if not is_valid_username(username):
            raise ValueError("Invalid username (no ':' or newlines allowed)")
        lines: List[str] = []
        if os.path.exists(self.db_path):
            with open(self.db_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    if not line.startswith(f"{username}:"):
                        lines.append(line)
        salt = secrets.token_bytes(16)
        digest = self.hash_password(password, salt)
        lines.append(f"{username}:{salt.hex()}:{digest}\n")
        tmp = self.db_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.writelines(lines)
        os.replace(tmp, self.db_path)

        if self.db is not None:
            try:
                self.db.create_user(username, password)
            except Exception:
                logger.exception("Failed to create user in database")


# --- Logging ---------------------------------------------------------------


def ensure_log_dir() -> None:
    if not os.path.exists(LOG_DIR):
        os.makedirs(LOG_DIR, exist_ok=True)


def log_entry(username: str, expression: str, result: str) -> None:
    """Add a timestamped entry to the daily CSV log and to the DB if possible."""
    ensure_log_dir()
    today_date = date.today().strftime("%d_%m_%Y")
    filename = os.path.join(LOG_DIR, f"logs_{today_date}.csv")
    file_exists = os.path.exists(filename)
    fields = ["user_name", "calculation", "result", "timestamp"]
    timestamp = datetime.utcnow().strftime("%d-%m-%Y %H:%M:%S")
    row = {
        "user_name": username,
        "calculation": expression,
        "result": result,
        "timestamp": timestamp,
    }

    try:
        with open(filename, mode="a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            if not file_exists:
                writer.writeheader()
            writer.writerow(row)
    except Exception:
        logger.exception("Failed to write CSV log entry")

    try:
        user_id = app_db.get_user_id(username)
        if user_id is not None:
            app_db.log_calculation(user_id, expression, result, notes=None)
    except Exception:
        logger.exception("Failed to write DB log entry")


# --- CLI helpers -----------------------------------------------------------


def interactive_create_first_user(user_mgr: UserManager) -> None:
    """If no users exist, prompt to create the first user."""
    users = user_mgr.load_users()
    if users:
        return
    print("No authorised users found. Create a user account.")
    while True:
        uname = input("New username: ").strip()
        if not is_valid_username(uname):
            print("Invalid username. No ':' or newlines allowed.")
            continue
        pwd = safe_getpass("New password: ")
        pwd2 = safe_getpass("Confirm password: ")
        if pwd != pwd2:
            print("Passwords do not match.")
            continue
        if len(pwd) < 6:
            print("Password too short; choose at least 6 characters sorry.")
            continue
        user_mgr.add_user_replace(uname, pwd)
        print(f"User '{uname}' created.")
        break


def login_prompt(user_mgr: UserManager, max_attempts: int = 3) -> Optional[str]:
    interactive_create_first_user(user_mgr)
    attempts = 0
    while attempts < max_attempts:
        uname = input("Username: ").strip()
        if uname.lower() == "quit":
            return None
        pwd = safe_getpass("Password: ")
        if user_mgr.verify_user(uname, pwd):
            return uname
        attempts += 1
        print("Invalid details.")
    return None


def write_users_txt(path: str, username: str, password: str) -> None:
    """Add or replace a user entry in users.txt using the same format as UserManager."""
    def hash_password(password_text: str, salt_bytes: bytes) -> str:
        h = hashlib.sha256()
        h.update(salt_bytes)
        h.update(password_text.encode("utf-8"))
        return h.hexdigest()

    lines: List[str] = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                if not line.startswith(f"{username}:"):
                    lines.append(line)
    salt = secrets.token_bytes(16)
    digest = hash_password(password, salt)
    lines.append(f"{username}:{salt.hex()}:{digest}\n")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    os.replace(tmp, path)


def create_user_cli() -> None:
    """Standalone helper to create a DB user and keep users.txt in sync."""
    db_conn = Database(
        host=DB_CONFIG["host"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        database=DB_CONFIG["database"],
    )

    username = input("New username: ").strip()
    if not username:
        print("Username required")
        return

    password = input("Password: ").strip()
    if not password:
        print("Password required")
        return

    try:
        user_id = db_conn.create_user(username, password)
    except Exception as exc:
        print("Error creating user in database:", exc)
        db_conn.close()
        return

    try:
        mgr = UserManager(db_path=USER_DB, db=None)
        mgr.add_user_replace(username, password)
    except Exception:
        try:
            write_users_txt(USER_DB, username, password)
        except Exception as exc:
            print("Warning: created DB user but failed to update users.txt:", exc)
    else:
        print(f"Created user {username} with id {user_id} (DB and users.txt updated)")
    finally:
        db_conn.close()


# --- Main program ----------------------------------------------------------


def main() -> None:
    calc = Calculator()
    user_mgr = UserManager(db=app_db)

    ops_two_arg: Dict[str, Tuple[str, Callable[..., float]]] = {
        "add": ("Add A + B", calc.add),
        "sub": ("Subtract A - B", calc.sub),
        "mul": ("Multiply A * B", calc.mul),
        "div": ("Divide A / B", calc.div),
        "percent": ("Percentage (A * B / 100)", calc.percent_of),
        "pctchange": ("Percentage change ((B - A) / A * 100)", calc.percent_change),
        "pow": ("Power A ** B", calc.power),
    }

    ops_one_arg: Dict[str, Tuple[str, Callable[..., float]]] = {
        "sqrt": ("Square root of A", calc.sqrt),
        "ln": ("Natural log of A", calc.ln),
        "log10": ("Log base 10 of A", calc.log10),
        "sin": ("Sine of angle A", calc.sin),
        "cos": ("Cosine of angle A", calc.cos),
        "tan": ("Tangent of angle A", calc.tan),
    }

    print("Simple business calculator (authorised users only)")
    print("Please log in. Type 'quit' as username to exit.\n")

    username = login_prompt(user_mgr)
    if username is None:
        print("Exiting. Authentication is needed.")
        return

    print(f"Welcome, {username}. Type 'help' to list commands, 'quit' to exit.")
    print("You can enter expressions like: 5+sin30.")
    print("Trig uses degrees by default. Type 'units' to toggle degrees/radians.\n")

    while True:
        try:
            cmd = input("Operation: ").strip()
            if not cmd:
                continue
            low = cmd.lower()
            if low == "quit":
                print("Exiting.")
                break

            if low == "help":
                print("\nBasic operations:")
                for key, val in ops_two_arg.items():
                    print(f"  {key:8} - {val[0]}")
                print("\nAdvanced operations:")
                for key, val in ops_one_arg.items():
                    print(f"  {key:8} - {val[0]}")
                print("\nOther:")
                print("  units      - toggle degrees/radians for trig")
                print("  createuser - create a new user (admin only)")
                print("  quit       - exit\n")
                continue

            if low == "units":
                calc.degrees = not calc.degrees
                mode = "degrees" if calc.degrees else "radians"
                print(f"Trig set to {mode}.")
                continue

            if low == "createuser":
                try:
                    new_uname = input("New username: ").strip()
                    if not is_valid_username(new_uname):
                        print("Invalid username. No ':' or newlines allowed.")
                        continue
                    new_pwd = safe_getpass("New password: ")
                    new_pwd2 = safe_getpass("Confirm password: ")
                    if new_pwd != new_pwd2:
                        print("Passwords do not match.")
                        continue
                    if len(new_pwd) < 6:
                        print("Password too short; choose at least 6 characters.")
                        continue
                    user_mgr.add_user_replace(new_uname, new_pwd)
                    print(f"User '{new_uname}' created.")
                    try:
                        log_entry(username, f"createuser {new_uname}", "USER_CREATED")
                    except Exception:
                        logger.exception("Failed to log createuser action")
                except Exception as exc:
                    print("Failed to create user:", exc)
                continue

            if low in ops_one_arg and low == cmd.lower():
                try:
                    a = get_input("Value A: ")
                    if a is None:
                        print("Exiting.")
                        break
                    result = ops_one_arg[low][1](a)
                except ZeroDivisionError:
                    print("Error:", ERR_DIV_ZERO)
                    log_entry(username, f"{low} {a}", ERR_DIV_ZERO)
                    continue
                except ValueError as ve:
                    msg = str(ve)
                    if msg == ERR_INVALID:
                        print("Error:", ERR_INVALID)
                    elif msg == ERR_MISSING:
                        print("Error:", ERR_MISSING)
                    elif msg == ERR_PCT_BASE_ZERO:
                        print("Error:", ERR_PCT_BASE_ZERO)
                    elif msg == ERR_SQRT_NEG:
                        print("Error:", ERR_SQRT_NEG)
                    elif msg == ERR_TAN_UNDEF:
                        print("Error:", ERR_TAN_UNDEF)
                    else:
                        print("Error:", msg)
                    log_entry(username, f"{low} {a}", f"ERROR: {msg}")
                    continue
                print(f"Result ({low}): {fmt(result)}")
                log_entry(username, f"{low} {a}", fmt(result))
                input("Press Enter to continue...")
                continue

            if low in ops_two_arg and low == cmd.lower():
                try:
                    a = get_input("Value A: ")
                    if a is None:
                        print("Exiting.")
                        break
                    b = get_input("Value B: ")
                    if b is None:
                        print("Exiting.")
                        break
                    result = ops_two_arg[low][1](a, b)
                except ZeroDivisionError:
                    print("Error:", ERR_DIV_ZERO)
                    log_entry(username, f"{low} A={a} B={b}", ERR_DIV_ZERO)
                    continue
                except ValueError as ve:
                    msg = str(ve)
                    if msg == ERR_INVALID:
                        print("Error:", ERR_INVALID)
                    elif msg == ERR_MISSING:
                        print("Error:", ERR_MISSING)
                    elif msg == ERR_PCT_BASE_ZERO:
                        print("Error:", ERR_PCT_BASE_ZERO)
                    elif msg == ERR_SQRT_NEG:
                        print("Error:", ERR_SQRT_NEG)
                    elif msg == ERR_TAN_UNDEF:
                        print("Error:", ERR_TAN_UNDEF)
                    else:
                        print("Error:", msg)
                    log_entry(username, f"{low} A={a} B={b}", f"ERROR: {msg}")
                    continue
                print(f"Result ({low}): {fmt(result)} - A={fmt(a)}, B={fmt(b)}")
                log_entry(username, f"{low} A={a} B={b}", fmt(result))
                input("Press Enter to continue...")
                continue

            # evaluate the input as an expression string
            try:
                result = evaluate_expression(cmd, calc)
            except ZeroDivisionError:
                print("Error:", ERR_DIV_ZERO)
                log_entry(username, cmd, ERR_DIV_ZERO)
                continue
            except ValueError as ve:
                msg = str(ve)
                if msg == ERR_INVALID:
                    print("Error:", ERR_INVALID)
                elif msg == ERR_MISSING:
                    print("Error:", ERR_MISSING)
                elif msg == ERR_PCT_BASE_ZERO:
                    print("Error:", ERR_PCT_BASE_ZERO)
                elif msg == ERR_SQRT_NEG:
                    print("Error:", ERR_SQRT_NEG)
                elif msg == ERR_TAN_UNDEF:
                    print("Error:", ERR_TAN_UNDEF)
                else:
                    print("Error:", msg)
                log_entry(username, cmd, f"ERROR: {msg}")
                continue

            print(f"Result (expr): {fmt(result)}")
            log_entry(username, cmd, fmt(result))
            input("Press Enter to continue...")
        except KeyboardInterrupt:
            print("\nInterrupted. Exiting.")
            break
        except Exception:
            logger.exception("Unexpected error in calculator loop")
            print("An unexpected error occurred; see log for details.")
            try:
                log_entry("system", "internal_error", "Unexpected error")
            except Exception:
                logger.exception("Failed to log internal error")


if __name__ == "__main__":
    main()
