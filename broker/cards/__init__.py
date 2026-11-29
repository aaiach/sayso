"""Card vault: one approval per payment.

  store.py   cards in the OS secret store (number, expiry, name, CVC) + the preferred card
  check.py   card number / expiry / CVC validation and the network from the number
  cli.py     the user's commands: add, list, prefer, remove (never the agent)

Fill flow: ../flows/vault_card.py; what one approval allows: ../approval/grants.py.
Accepted limit: like any per-user secret store, the keyring doesn't stop programs running as
the same user (an agent with a shell) from reading it.
"""
