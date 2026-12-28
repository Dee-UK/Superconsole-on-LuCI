/*
 * RG600L EIF interface-up confirmation: the one modem handshake r43
 * mtk_netagent performed that the SuperConsole runtime lacked.
 *
 * After a data call the modem sends INTERNAL_EIF_IND (IFUP, transaction)
 * to the netagent MIPC client (ttyCMIPC3) and expects INTERNAL_EIF_REQ in
 * reply. This process sends only that reply, plus read-only DATA_GET_CALL
 * queries. It changes no Linux interface, address, route, DNS or UCI state:
 * netifd and radiod keep ownership.
 *
 * Rules:
 *  - PS0 only. Interface = transaction % 100.
 *  - IFUP is confirmed only when the modem's own call table (DATA_GET_CALL,
 *    call ids 0..15) has a call with that transaction and interface whose
 *    APN type is known and is neither IMS nor emergency (the vendor agent
 *    leaves those to the modem). No matching call: not confirmed. The
 *    Quectel call path sends no WWAN activation indications, so the call
 *    table is the authority.
 *  - At most one accepted confirmation per transaction; a duplicate IFUP is
 *    ignored until IFDOWN, or a new IFUP on the same interface, retires it.
 *    A failed or unanswered confirmation may be retried by a later IFUP.
 *  - The SDK types CMD as uint8; r43 netagent sends four bytes. A request
 *    the modem rejects as INVALID_PARAMETERS (21) is resent once that way.
 *  - Other EIF commands and malformed indications are logged, never answered.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

enum {
	PS0 = 0x10,
	GET_CALL_REQ = 0x0205,
	GET_CALL_CNF = 0x0206,
	EIF_REQ = 0x0313,
	EIF_CNF = 0x0314,
	EIF_IND = 0x4302,
	T_RESULT = 0x0000,
	T_TRANSID = 0x0100, /* EIF */
	T_CMD = 0x0101,     /* EIF */
	T_MTU = 0x0103,     /* EIF */
	T_CALL_ID = 0x0101,     /* GET_CALL_REQ, uint8 */
	T_CALL_IFACE = 0x0125,  /* GET_CALL_CNF, uint32 */
	T_CALL_APN = 0x0128,    /* GET_CALL_CNF, uint32 APN type bits */
	T_CALL_TRANS = 0x0129,  /* GET_CALL_CNF, uint32 */
	CMD_IFUP = 0,
	CMD_IFDOWN = 1,
	APN_IMS = 0x2,
	APN_EMERGENCY = 0x100,
	RESULT_INVALID_PARAMETERS = 21,
	INTERFACES = 100,
	CALL_IDS = 16,
	QUERY_TIMEOUT_MS = 2000,
	LOOKUP_ATTEMPTS = 3,
	SLOTS = 32,
	CNF_TIMEOUT_S = 10,
};

/* mipc_msg_t begins with this 16-byte header (SDK mipc_msg.h). */
struct mipc_hdr {
	uint32_t magic;
	uint16_t padding[2];
	uint8_t sim_ps_id;
	uint8_t flag;
	uint16_t msg_id;
	uint16_t txid;
	uint16_t len;
};

static struct {
	int (*init)(const char *);
	void (*deinit)(void);
	int (*register_ind)(int, int, void *, void *, void *);
	int (*unregister_ind)(int, int);
	void *(*msg_init)(uint16_t, int);
	void (*msg_deinit)(void *);
	int (*add_tlv)(void *, uint16_t, uint16_t, const void *);
	int (*async)(void *, void *, void *, void *);
	void *(*get_val)(void *, uint16_t, uint16_t *);
	void (*set_timeout_once)(uint32_t);
	void *(*sync_timeout)(void *);
} api;

enum state { FREE, LOOKUP, QUEUED, SENT, ACCEPTED, FAILED };
struct slot {
	uint32_t transaction;
	enum state state;
	uint8_t width;      /* CMD bytes: 1 (SDK), then 4 (r43) once */
	uint8_t generation; /* guards against a late reply to a reused slot */
	uint8_t attempts;   /* call-table lookups so far */
	time_t sent;
};

static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wake = PTHREAD_COND_INITIALIZER;
static struct slot slots[SLOTS];
static volatile sig_atomic_t stopping, registered;

/* mipc_init retries until the CCCI port opens; leave at once if asked to stop then. */
static void stop(int sig)
{
	(void)sig;
	if (!registered)
		_exit(0);
	stopping = 1;
}

static int scalar(void *msg, uint16_t type, void *value, uint16_t width)
{
	uint16_t length = 0;
	const void *p = api.get_val(msg, type, &length);
	if (!p || length != width)
		return 0;
	memcpy(value, p, width);
	return 1;
}

static struct slot *find(uint32_t transaction)
{
	for (int i = 0; i < SLOTS; i++)
		if (slots[i].state != FREE && slots[i].transaction == transaction)
			return &slots[i];
	return NULL;
}

static void release(struct slot *s)
{
	fprintf(stderr, "eif: transaction %u retired\n", s->transaction);
	s->state = FREE;
	s->generation++;
}

static void interface_up(uint32_t transaction)
{
	struct slot *s = find(transaction);
	if (s && s->state != FAILED) {
		fprintf(stderr, "eif: transaction %u: duplicate IFUP ignored\n", transaction);
		return;
	}
	/* A new transaction on an interface supersedes the old one. */
	for (int i = 0; i < SLOTS; i++)
		if (&slots[i] != s && slots[i].state != FREE &&
		    slots[i].transaction % INTERFACES == transaction % INTERFACES)
			release(&slots[i]);
	for (int i = 0; !s && i < SLOTS; i++)
		if (slots[i].state == FREE)
			s = &slots[i];
	if (!s) {
		fprintf(stderr, "eif: transaction %u: no free slot, not confirmed\n", transaction);
		return;
	}
	s->transaction = transaction;
	s->state = LOOKUP;
	s->attempts = 0;
	s->width = 1;
	s->generation++;
	pthread_cond_signal(&wake);
}

static void indication(void *msg, void *priv)
{
	const struct mipc_hdr *h = msg;
	uint32_t transaction, mtu = 0;
	uint8_t cmd;
	(void)priv;
	if (!h || h->sim_ps_id != PS0 || h->msg_id != EIF_IND ||
	    !scalar(msg, T_TRANSID, &transaction, 4) || transaction == UINT32_MAX ||
	    !scalar(msg, T_CMD, &cmd, 1)) {
		fprintf(stderr, "eif: malformed indication ignored\n");
		return;
	}
	scalar(msg, T_MTU, &mtu, 4);
	pthread_mutex_lock(&mutex);
	fprintf(stderr, "eif: indication transaction %u cmd %u mtu %u\n", transaction, cmd, mtu);
	if (cmd == CMD_IFUP) {
		interface_up(transaction);
	} else if (cmd == CMD_IFDOWN) {
		struct slot *s = find(transaction);
		if (s)
			release(s);
	}
	pthread_mutex_unlock(&mutex);
}

/*
 * Read-only call-table lookup, without the mutex. Returns 1 and the APN type
 * when a call carries this transaction on this interface, 0 when none does.
 */
static int lookup(uint32_t transaction, uint32_t *apn_type)
{
	for (uint8_t id = 0; id < CALL_IDS && !stopping; id++) {
		void *q = api.msg_init(GET_CALL_REQ, PS0), *c = NULL;
		uint32_t result = UINT32_MAX, trans = 0, iface = 0, type = 0;
		int match = 0;
		if (!q)
			return 0;
		if (!api.add_tlv(q, T_CALL_ID, 1, &id)) {
			api.set_timeout_once(QUERY_TIMEOUT_MS);
			c = api.sync_timeout(q);
		}
		api.msg_deinit(q);
		if (!c)
			continue;
		if (((const struct mipc_hdr *)c)->msg_id == GET_CALL_CNF &&
		    scalar(c, T_RESULT, &result, 4) && result == 0 &&
		    scalar(c, T_CALL_TRANS, &trans, 4) && trans == transaction) {
			match = scalar(c, T_CALL_IFACE, &iface, 4) &&
				scalar(c, T_CALL_APN, &type, 4);
			fprintf(stderr, "eif: transaction %u call %u interface %d apn-type 0x%x\n",
				transaction, id, match ? (int)iface : -1, match ? type : 0);
			match = match && iface == transaction % INTERFACES;
		}
		api.msg_deinit(c);
		if (match) {
			*apn_type = type;
			return 1;
		}
	}
	return 0;
}

/* Called with the mutex held; drops it around the queries. */
static void check_call(struct slot *s)
{
	uint32_t transaction = s->transaction, apn_type = 0;
	uint8_t generation = s->generation;
	int found;
	s->attempts++;
	pthread_mutex_unlock(&mutex);
	found = lookup(transaction, &apn_type);
	pthread_mutex_lock(&mutex);
	if (s->state != LOOKUP || s->generation != generation)
		return; /* retired meanwhile */
	if (!found) {
		if (s->attempts < LOOKUP_ATTEMPTS)
			return; /* next tick */
		fprintf(stderr, "eif: transaction %u: no matching call, not confirmed\n", transaction);
		release(s);
	} else if (!apn_type || apn_type & (APN_IMS | APN_EMERGENCY)) {
		fprintf(stderr, "eif: transaction %u: apn-type 0x%x, left to the modem\n",
			transaction, apn_type);
		release(s);
	} else {
		s->state = QUEUED;
	}
}

static void confirmed(void *msg, void *priv)
{
	uintptr_t token = (uintptr_t)priv;
	struct slot *s = &slots[token & 0xff];
	const struct mipc_hdr *h = msg;
	uint32_t result = UINT32_MAX;
	if (!h || h->msg_id != EIF_CNF || !scalar(msg, T_RESULT, &result, 4))
		result = UINT32_MAX;
	pthread_mutex_lock(&mutex);
	if (s->state != SENT || s->generation != (uint8_t)(token >> 8)) {
		fprintf(stderr, "eif: late confirmation ignored\n");
	} else {
		fprintf(stderr, "eif: transaction %u cmd-width %u result %d\n",
			s->transaction, s->width, (int)result);
		if (result == 0) {
			s->state = ACCEPTED;
		} else if (result == RESULT_INVALID_PARAMETERS && s->width == 1) {
			s->state = QUEUED;
			s->width = 4;
			s->generation++;
			pthread_cond_signal(&wake);
		} else {
			s->state = FAILED;
		}
	}
	pthread_mutex_unlock(&mutex);
}

/* Called with the mutex held; drops it around the library call. */
static void send_request(struct slot *s)
{
	uint32_t transaction = s->transaction, wide = CMD_IFUP;
	uint8_t narrow = CMD_IFUP, width = s->width;
	uintptr_t token = (uintptr_t)(s - slots) | (uintptr_t)s->generation << 8;
	void *q;
	int ok;
	s->state = SENT;
	s->sent = time(NULL);
	pthread_mutex_unlock(&mutex);
	q = api.msg_init(EIF_REQ, PS0);
	ok = q && !api.add_tlv(q, T_TRANSID, 4, &transaction) &&
	     !api.add_tlv(q, T_CMD, width, width == 1 ? (void *)&narrow : (void *)&wide) &&
	     api.async(q, (void *)confirmed, NULL, (void *)token) == 0;
	if (q)
		api.msg_deinit(q);
	pthread_mutex_lock(&mutex);
	if (!ok && s->state == SENT && s->generation == (uint8_t)(token >> 8)) {
		s->state = FAILED;
		fprintf(stderr, "eif: transaction %u request not sent\n", transaction);
	}
}

int main(int argc, char **argv)
{
	struct sigaction action = { .sa_handler = stop };
	void *library;
	if (argc != 3 || strcmp(argv[1], "--library") || argv[2][0] != '/')
		return 64;
	sigemptyset(&action.sa_mask);
	if (sigaction(SIGTERM, &action, NULL) || sigaction(SIGINT, &action, NULL))
		return 71;
	library = dlopen(argv[2], RTLD_NOW | RTLD_LOCAL);
	if (!library)
		return 69;
#define LOAD(field, symbol) \
	if (!(*(void **)&api.field = dlsym(library, symbol))) return 69;
	LOAD(init, "mipc_init") LOAD(deinit, "mipc_deinit")
	LOAD(register_ind, "mipc_msg_register_ind_api")
	LOAD(unregister_ind, "mipc_msg_unregister_ind_api")
	LOAD(msg_init, "mipc_msg_init") LOAD(msg_deinit, "mipc_msg_deinit")
	LOAD(add_tlv, "mipc_msg_add_tlv") LOAD(async, "mipc_msg_async_api")
	LOAD(get_val, "mipc_msg_get_val_ptr")
	LOAD(set_timeout_once, "mipc_msg_set_timeout_once")
	LOAD(sync_timeout, "mipc_msg_sync_timeout")
#undef LOAD
	if (api.init("netagent"))
		return 75;
	if (api.register_ind(PS0, EIF_IND, (void *)indication, NULL, NULL)) {
		api.deinit();
		return 75;
	}
	registered = 1;
	fprintf(stderr, "eif: ready\n");
	pthread_mutex_lock(&mutex);
	while (!stopping) {
		struct timespec until;
		time_t now = time(NULL);
		for (int i = 0; i < SLOTS && !stopping; i++) {
			struct slot *s = &slots[i];
			if (s->state == LOOKUP)
				check_call(s);
			if (s->state == QUEUED) {
				send_request(s);
			} else if (s->state == SENT && now - s->sent >= CNF_TIMEOUT_S) {
				s->state = FAILED;
				fprintf(stderr, "eif: transaction %u no confirmation\n", s->transaction);
			}
		}
		clock_gettime(CLOCK_REALTIME, &until);
		until.tv_sec += 1;
		pthread_cond_timedwait(&wake, &mutex, &until);
	}
	pthread_mutex_unlock(&mutex);
	api.unregister_ind(PS0, EIF_IND);
	api.deinit();
	return 0;
}
