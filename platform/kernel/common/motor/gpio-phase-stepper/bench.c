/* SPDX-License-Identifier: GPL-2.0-only */
/* Operator-only first-trial client, never installed as a product motion owner.
 * One bounded relative request. No loop, homing, position claim or retry.
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "stepper-api.h"

static volatile sig_atomic_t interrupted;
static void caught(int signo) { (void)signo; interrupted = 1; }

static bool number(const char *s, long lo, long hi, long *out)
{
	char *end;
	long n;
	errno = 0;
	n = strtol(s, &end, 10);
	if (errno || !*s || *end || n < lo || n > hi)
		return false;
	*out = n;
	return true;
}

struct stop_context {
	int fd, error;
	unsigned int delay_ms;
	atomic_bool done, sent;
};

static void *stopper(void *opaque)
{
	struct stop_context *s = opaque;
	struct timespec tick = { .tv_nsec = 1000000 };
	struct sc_stepper_info info;
	sigset_t blocked;
	sigemptyset(&blocked);
	sigaddset(&blocked, SIGINT);
	sigaddset(&blocked, SIGTERM);
	pthread_sigmask(SIG_BLOCK, &blocked, NULL);
	for (unsigned int i = 0; i < 1000 && !atomic_load(&s->done); i++) {
		if (ioctl(s->fd, SC_STEPPER_GET_INFO, &info)) {
			s->error = errno;
			return NULL;
		}
		if (info.running) {
			struct timespec delay = { .tv_nsec = (long)s->delay_ms * 1000000 };
			nanosleep(&delay, NULL);
			if (!atomic_load(&s->done)) {
				atomic_store(&s->sent, true);
				if (ioctl(s->fd, SC_STEPPER_STOP))
					s->error = errno;
			}
			return NULL;
		}
		nanosleep(&tick, NULL);
	}
	return NULL;
}

static void report(const struct sc_stepper_info *i, int move_error, bool stopped)
{
	printf("{\"api\":%u,\"max_steps\":%u,\"min_interval_us\":%u,"
	       "\"max_interval_us\":%u,\"max_duration_ms\":%u,\"running\":%u,"
	       "\"completed_electrical_steps\":%d,\"move_errno\":%d,"
	       "\"stop_sent\":%s,\"interrupted\":%s}\n",
	       i->version, i->max_steps, i->min_interval_us, i->max_interval_us,
	       i->max_duration_ms, i->running, i->completed_steps, move_error,
	       stopped ? "true" : "false", interrupted ? "true" : "false");
}

int main(int argc, char **argv)
{
	struct sc_stepper_info info;
	struct sc_stepper_move move = { .version = SC_STEPPER_API_VERSION };
	struct sigaction action = { .sa_handler = caught };
	struct stat st;
	struct stop_context stop;
	pthread_t thread;
	bool moving = argc >= 3 && !strcmp(argv[2], "move");
	long steps = 0, interval = 0, stop_ms = 0;
	int fd, result = 1, move_error = 0;
	if ((argc != 3 || strcmp(argv[2], "info")) &&
	    (!moving || (argc != 5 && argc != 6) ||
	     !number(argv[3], -8, 8, &steps) || !steps ||
	     !number(argv[4], 4000, 10000, &interval) ||
	     (argc == 6 && !number(argv[5], 1, 100, &stop_ms)))) {
		fprintf(stderr, "usage: bench DEVICE info | DEVICE move STEPS INTERVAL_US [STOP_AFTER_MS]\n");
		return 2;
	}
	if (geteuid() || strncmp(argv[1], "/dev/gpio-stepper-", 18) ||
	    !argv[1][18] || strchr(argv[1] + 18, '/')) {
		fprintf(stderr, "root and an explicitly selected native stepper node required\n");
		return 2;
	}
	fd = open(argv[1], O_RDWR | O_CLOEXEC | O_NOFOLLOW);
	if (fd < 0) { perror("open"); return 1; }
	if (fstat(fd, &st) || !S_ISCHR(st.st_mode) || st.st_uid ||
	    ioctl(fd, SC_STEPPER_GET_INFO, &info) ||
	    info.version != SC_STEPPER_API_VERSION || info.reserved || info.running) {
		fprintf(stderr, "native identity/API or idle-state check failed\n");
		goto out;
	}
	if (!moving) { report(&info, 0, false); result = 0; goto out; }
	if ((unsigned long)labs(steps) > info.max_steps || interval < info.min_interval_us ||
	    interval > info.max_interval_us || info.max_duration_ms > 200 ||
	    (unsigned long)labs(steps) * interval > (unsigned long)info.max_duration_ms * 1000) {
		fprintf(stderr, "request differs from first-trial limits\n");
		goto out;
	}
	move.steps = steps;
	move.interval_us = interval;
	sigemptyset(&action.sa_mask);
	if (sigaction(SIGINT, &action, NULL) || sigaction(SIGTERM, &action, NULL))
		goto out;
	stop = (struct stop_context){ .fd = fd, .delay_ms = stop_ms };
	atomic_init(&stop.done, false);
	atomic_init(&stop.sent, false);
	if (stop_ms && pthread_create(&thread, NULL, stopper, &stop))
		goto out;
	if (ioctl(fd, SC_STEPPER_MOVE, &move))
		move_error = errno;
	atomic_store(&stop.done, true);
	if (stop_ms)
		pthread_join(thread, NULL);
	if (ioctl(fd, SC_STEPPER_GET_INFO, &info)) { perror("final info"); goto out; }
	report(&info, move_error, atomic_load(&stop.sent));
	if (stop.error || info.running || interrupted)
		goto out;
	result = stop_ms ? !(atomic_load(&stop.sent) && move_error == ECANCELED) : !!move_error;
out:
	if (close(fd)) { perror("close"); result = 1; }
	return result;
}
