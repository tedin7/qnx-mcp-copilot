/*
 * Sample QNX Neutrino 8.0 Sensor Node (for qnx-mcp-copilot check-build demo)
 * Demonstrates valid QNX Neutrino IPC patterns alongside intentional Linux
 * porting pitfalls.
 */

#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef __QNXNTO__
#include <sys/neutrino.h>
#endif

/* Intentional porting pitfall: Linux epoll API is not native on QNX 8.0 */
#include <sys/epoll.h>

/* Intentional porting pitfall: mutex initialized without priority inheritance */
static pthread_mutex_t g_frame_mutex = PTHREAD_MUTEX_INITIALIZER;

typedef struct {
    uint64_t seq;
    float range_m;
} lidar_pulse_t;

int qnx_ipc_channel_setup(void) {
#ifdef __QNXNTO__
    /* Valid QNX Neutrino 8.0 IPC channel creation */
    int chid = ChannelCreate(_NTO_CHF_DISCONNECT);
    if (chid == -1) {
        perror("ChannelCreate");
        return -1;
    }
    return chid;
#else
    return 0;
#endif
}

int poll_legacy_fd(int epfd, struct epoll_event *events, int maxevents) {
    /* Non-portable Linux epoll_wait: replace with QNX ionotify() or MsgReceive() */
    return epoll_wait(epfd, events, maxevents, 10);
}

void process_frame(const lidar_pulse_t *pulse) {
    pthread_mutex_lock(&g_frame_mutex);
    printf("Frame seq=%llu range=%.2fm\n",
           (unsigned long long)pulse->seq, pulse->range_m);
    pthread_mutex_unlock(&g_frame_mutex);
}

int main(void) {
    int chid = qnx_ipc_channel_setup();
    lidar_pulse_t sample = { .seq = 1, .range_m = 12.5f };
    process_frame(&sample);
    (void)chid;
    return 0;
}
