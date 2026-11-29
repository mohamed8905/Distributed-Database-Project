import threading
from database import transfer_money, show_accounts


def make_transfer(transfer_id):
    transfer_money(transfer_id, 1, 2, 10)


threads = []

for i in range(30, 40):
    thread = threading.Thread(
        target=make_transfer,
        args=(i,)
    )
    threads.append(thread)


for thread in threads:
    thread.start()


for thread in threads:
    thread.join()


print("\nFinal Accounts:")
show_accounts()