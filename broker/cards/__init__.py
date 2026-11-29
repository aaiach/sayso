"""Card vault and grants: one approval per payment.

  store.py   cards in the OS secret store (number, expiry, name, CVC) + the preferred card
  check.py   card number / expiry / CVC validation and the network from the number
  grants.py  what an approval allows: one card, one site + certificate, 3 min, 5 fills
  cli.py     the user's commands: add, list, prefer, remove (never the agent)

Fill flow: ../flows/vault_card.py. Accepted limit: like any per-user secret store, the
keyring doesn't stop programs running as the same user (an agent with a shell) from reading it.
"""
