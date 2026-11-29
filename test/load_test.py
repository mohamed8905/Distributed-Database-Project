
import threading
import time
from database import transfer_money

number_of_transfers = 50

success_count = 0
failure_count = 0

lock = threading.Lock()


def make_transfer(transfer_id):

    global success_count, failure_count

    result = transfer_money(transfer_id, 1, 2, 1)

    with lock:

        if result:
            success_count += 1
        else:
            failure_count += 1


threads = []

start_time = time.time()

for i in range(100, 100 + number_of_transfers):

    thread = threading.Thread(target=make_transfer, args=(i,))
    threads.append(thread)


for thread in threads:
    thread.start()


for thread in threads:
    thread.join()


end_time = time.time()

total_time = end_time - start_time

print("\n========== LOAD TEST RESULTS ==========")
print("Total Transfers:", number_of_transfers)
print("Successful Transfers:", success_count)
print("Failed Transfers:", failure_count)
print("Total Execution Time:", round(total_time, 2), "seconds")
print("Average Time Per Transfer:", round(total_time / number_of_transfers, 3), "seconds")
