.PHONY: serve tunnel
serve: setup
	@$(STATION) serve

# Run on a client with an enrolled "krotoa" SSH alias. No LAN listener.
tunnel:
	@exec ssh -N -T -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -L 127.0.0.1:18087:127.0.0.1:18086 krotoa
