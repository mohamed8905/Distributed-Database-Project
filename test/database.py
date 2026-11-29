import psycopg2
import time

def get_connection():

    nodes = [26257, 26258, 26259]

    for port in nodes:

        try:
            connection = psycopg2.connect(
                host="localhost",
                port=port,
                database="bank",
                user="root",
                sslmode="disable",
                connect_timeout=5
            )

            print(f"Connected to Node on port {port}")
            return connection

        except psycopg2.OperationalError:
            print(f"Node on port {port} is unavailable. Trying next node...")

    raise Exception("All database nodes are unavailable")


def show_accounts():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT account_id, owner_name, balance  FROM accounts LIMIT 7")

    accounts = cursor.fetchall()

    for account in accounts:
        print(account)

    cursor.close()
    connection.close()






def transfer_money(transfer_id, from_account, to_account, amount):

    if amount <= 0:
        print("Transfer failed: Amount must be positive")
        return False

    if from_account == to_account:
        print("Transfer failed: Cannot transfer to the same account")
        return False

    for attempt in range(10):

        connection = None
        cursor = None

        try:
            connection = get_connection()
            cursor = connection.cursor()

            cursor.execute(
                """
                INSERT INTO transfers
                (transfer_id, from_account_id, to_account_id, amount)
                VALUES (%s, %s, %s, %s)
                """,
                (transfer_id, from_account, to_account, amount)
            )

            cursor.execute(
                """
                UPDATE accounts
                SET balance = balance - %s
                WHERE account_id = %s AND balance >= %s
                """,
                (amount, from_account, amount)
            )

            if cursor.rowcount == 0:
                raise ValueError("Account not found or insufficient balance")

            cursor.execute(
                """
                UPDATE accounts
                SET balance = balance + %s
                WHERE account_id = %s
                """,
                (amount, to_account)
            )

            if cursor.rowcount == 0:
                raise ValueError("Receiver account not found")

            connection.commit()

            print("Transfer completed successfully!")
            return True

        except psycopg2.Error as error:

            if connection:
                connection.rollback()

            if error.pgcode == "23505":

                cursor.execute(
                    """
                    SELECT from_account_id, from_account_id, amount
                    FROM transfers
                    WHERE transfer_id = %s
                    """,
                    (transfer_id,)
                )

                existing = cursor.fetchone()

                if existing:
                    if (
                        existing[0] == from_account
                        and existing[1] == to_account
                        and existing[2] == amount
                    ):
                        print("Transfer already processed. No duplicate transfer.")
                        return True
                    else:
                        print("Transfer ID already used for a different transfer.")
                        return False

            if error.pgcode == "40001" and attempt < 9:

                print(f"Serialization failure. Retrying... Attempt {attempt + 2}/10")

                time.sleep(0.2 * (attempt + 1))
                continue

            print("Transfer failed:", error)
            return False

        except Exception as error:

            if connection:
                connection.rollback()

            print("Transfer failed:", error)
            return False

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return False


if __name__ == "__main__":

    show_accounts()