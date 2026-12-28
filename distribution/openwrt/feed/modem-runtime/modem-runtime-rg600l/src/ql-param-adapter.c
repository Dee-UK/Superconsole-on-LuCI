/*
 * Fixed-length libqlnet data-call fields for the retained ql_datacall client.
 *
 * libqlnet stores the APN, user name and password in fixed fields of its
 * data-call parameter (150, 127 and 127 bytes). For a non-empty string its
 * setters validate it and then memcpy the whole field length from the
 * caller's pointer, whatever the string length. ql_datacall passes json-c's
 * string storage directly, so a short string near the end of a mapping makes
 * libqlnet read past it and fault (Y5 slot A, set_apn_name, exit 139).
 *
 * This preload, used only for ql_datacall, gives a shorter string a
 * zero-padded buffer of the field length. A string at least as long as the
 * field already provides every byte that libqlnet reads, so it is passed
 * through. The bytes stored in the parameter, and every return code, match
 * a direct call made with a readable buffer. No vendor file is changed.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>

#define QL_APN_FIELD 150
#define QL_AUTH_FIELD 127
#define EXPORT __attribute__((visibility("default")))

typedef int (*ql_string_setter)(void *param, const char *value);

static int forward(const char *symbol, void *param, const char *value, size_t field)
{
	ql_string_setter real = (ql_string_setter)dlsym(RTLD_NEXT, symbol);
	char padded[QL_APN_FIELD] = {0};
	size_t length;
	int result;

	if (!real)
		return -1;
	if (!value)
		return real(param, value);
	length = strnlen(value, field);
	if (length == field)
		return real(param, value);
	memcpy(padded, value, length);
	result = real(param, padded);
	explicit_bzero(padded, sizeof(padded));
	return result;
}

EXPORT int ql_data_call_param_set_apn_name(void *param, const char *value)
{
	return forward(__func__, param, value, QL_APN_FIELD);
}

EXPORT int ql_data_call_param_set_user_name(void *param, const char *value)
{
	return forward(__func__, param, value, QL_AUTH_FIELD);
}

EXPORT int ql_data_call_param_set_user_password(void *param, const char *value)
{
	return forward(__func__, param, value, QL_AUTH_FIELD);
}
