# Shared algorithm selection for the firmware and the native SSH integration test.
WOLFSSL := $(DEPS_DIR)/wolfssl
WOLFSSH := $(DEPS_DIR)/wolfssh
CRYPTO_CPPFLAGS := -DWOLFSSL_USER_SETTINGS -I$(PI5) -I$(WOLFSSL) -I$(WOLFSSH)
CRYPT_SRC := aes asn coding curve25519 ed25519 error fe_operations ge_operations \
             hash hmac kdf logging memory random sha256 sha512 sp_int wc_port wolfmath
SSH_SRC := internal io log ossh port ssh
CRYPTO_OBJ := $(addprefix $(OUT)/wolfcrypt/,$(addsuffix .o,$(CRYPT_SRC))) \
              $(addprefix $(OUT)/wolfssh/,$(addsuffix .o,$(SSH_SRC)))
$(OUT)/wolfcrypt/%.o: $(WOLFSSL)/wolfcrypt/src/%.c $(PI5)/user_settings.h $(PI5)/crypto.mk
	@mkdir -p $(@D)
	$(CRYPTO_CC) $(CRYPTO_CFLAGS) $(CRYPTO_CPPFLAGS) -MMD -MP -c $< -o $@
$(OUT)/wolfssh/%.o: $(WOLFSSH)/src/%.c $(PI5)/user_settings.h $(PI5)/crypto.mk
	@mkdir -p $(@D)
	$(CRYPTO_CC) $(CRYPTO_CFLAGS) $(CRYPTO_CPPFLAGS) -MMD -MP -c $< -o $@
$(OUT)/libssh.a: $(CRYPTO_OBJ) $(PI5)/crypto.mk
	@rm -f $@.tmp
	$(CRYPTO_AR) rcsD $@.tmp $(CRYPTO_OBJ)
	@mv $@.tmp $@
-include $(CRYPTO_OBJ:.o=.d)
