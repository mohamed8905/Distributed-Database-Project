
import threading
from database import get_connection


# Create table
connection = get_connection()
cursor = connection.cursor()

cursor.execute("""
    CREATE TABLE IF NOT EXISTS concurrent_test (
        insert_id INT PRIMARY KEY,
        thread_name STRING,
        created_at TIMESTAMP DEFAULT current_timestamp()
    )
""")

connection.commit()
cursor.close()
connection.close()


# Insert function
def insert_data(insert_id):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO concurrent_test (insert_id, thread_name)
            VALUES (%s, %s)
            """,
            (insert_id, threading.current_thread().name)
        )

        connection.commit()
        print(f"Insert {insert_id} completed successfully!")

    except Exception as error:
        connection.rollback()
        print(f"Insert {insert_id} failed:", error)

    finally:
        cursor.close()
        connection.close()


# Create threads
threads = []

for i in range(1, 6):
    thread = threading.Thread(
        target=insert_data,
        args=(i,)
    )
    threads.append(thread)


# Start threads
for thread in threads:
    thread.start()

# Wait for threads
for thread in threads:
    thread.join()


print("\nAll insert operations finished.")
