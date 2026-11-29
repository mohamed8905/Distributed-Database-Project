
import threading
import time
import psycopg2
from database import get_connection


# Create test table
connection = get_connection()
cursor = connection.cursor()

cursor.execute("""
    CREATE TABLE IF NOT EXISTS retry_counter (
        id INT PRIMARY KEY,
        value INT NOT NULL
    )
""")

cursor.execute("""
    UPSERT INTO retry_counter (id, value)
    VALUES (1, 0)
""")

connection.commit()
cursor.close()
connection.close()


# Synchronize threads
barrier = threading.Barrier(10)


# Update function with automatic retry
def update_counter(thread_id):

    for attempt in range(10):

        connection = get_connection()
        cursor = connection.cursor()

        try:
            cursor.execute(
                "SELECT value FROM retry_counter WHERE id = 1"
            )

            current_value = cursor.fetchone()[0]

            if attempt == 0:
                barrier.wait()

            cursor.execute(
                """
                UPDATE retry_counter
                SET value = %s
                WHERE id = 1
                """,
                (current_value + 1,)
            )

            connection.commit()

            print(f"Thread {thread_id} completed!")
            return

        except psycopg2.Error as error:

            connection.rollback()

            if error.pgcode == "40001":
                print(f"Thread {thread_id}: Serialization failure. Retrying...")

                if attempt < 9:
                    time.sleep(0.1)
                    continue

            print(f"Thread {thread_id} failed:", error)
            return

        finally:
            cursor.close()
            connection.close()


# Create 10 threads
threads = []

for i in range(1, 11):
    thread = threading.Thread(
        target=update_counter,
        args=(i,)
    )
    threads.append(thread)


# Start threads
for thread in threads:
    thread.start()

for thread in threads:
    thread.join()


# Show final counter
connection = get_connection()
cursor = connection.cursor()

cursor.execute("SELECT * FROM retry_counter WHERE id = 1")

print("\nFinal Counter:")
print(cursor.fetchone())

cursor.close()
connection.close()
