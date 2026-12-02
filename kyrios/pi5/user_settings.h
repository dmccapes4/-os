#ifndef KYRIOS_WOLF_SETTINGS_H
#define KYRIOS_WOLF_SETTINGS_H

#define WOLFCRYPT_ONLY
#define WOLFSSL_WOLFSSH
#define SINGLE_THREADED
#define NO_FILESYSTEM
#define NO_DEV_RANDOM
#define HAVE_HASHDRBG
#define CUSTOM_RAND_GENERATE_SEED kyrios_random_seed
int kyrios_random_seed(unsigned char *output, unsigned int size);

#define HAVE_CURVE25519
#define HAVE_ED25519
#define WOLFSSL_ED25519_STREAMING_VERIFY
#define WOLFSSL_SHA512
#define WOLFSSL_AES_COUNTER
#define WOLFSSL_AES_DIRECT
#define HAVE_AESGCM
#define WOLFSSL_BASE64_ENCODE
#define NO_RSA
#define NO_DH
#define NO_DSA
#define NO_DES3
#define NO_RC4
#define NO_MD5
#define NO_SHA
#define NO_PWDBASED
#define WOLFSSL_NO_SOCK
#define WOLFSSL_NO_WRITEV

#define NO_WOLFSSH_CLIENT
#define WOLFSSH_USER_IO
#ifndef KYRIOS_WIFI
#define WOLFSSH_ALLOW_USERAUTH_NONE
#endif
#define WOLFSSH_TERM
#define NO_TERMIOS
#define WOLFSSH_NO_TIMESTAMP
#endif
