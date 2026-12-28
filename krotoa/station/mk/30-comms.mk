.PHONY: calls call answer hangup tone voicemail sms inbox browser email ssh blessh
calls: setup      ## review | list calls and their states
call: setup       ## review | dial a phone number
answer: setup     ## review | answer a ringing call
hangup: setup     ## review | end a call
tone: setup       ## review | send one touch tone during a call
voicemail: setup  ## review | call carrier voicemail
sms: setup        ## review | send a text message
inbox: setup      ## review | list and read received texts
browser: setup    ## review | browse the web in w3m
email: setup      ## review | open the NeoMutt mail client
ssh: setup        ## review | network SSH to an enrolled alias
blessh: setup     ## review | fleet SSH over Bluetooth LE
calls call answer hangup tone voicemail sms inbox browser email ssh blessh:
	@$(STATION) tool $@
