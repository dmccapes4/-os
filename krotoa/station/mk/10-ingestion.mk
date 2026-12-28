.PHONY: microphone whisper dictate voice ramble
whisper: setup
	@$(STATION) check-whisper

microphone: whisper
	@$(STATION) check-mic

dictate: microphone
	@$(STATION) dictate

voice ramble: microphone model
	@$(STATION) $@
