/*
 * Messages between MyHDL and a VPI module.
 *
 * Each message is one line ended by '\n', of any length: a value of a
 * wide signal, or many signals with long names, do not fit any fixed
 * buffer, and a pipe may deliver a long message in several reads.
 *
 * The module that includes this file defines, before including it,
 *
 *   static int pipe_read(void *buf, size_t count);
 *   static int pipe_write(const void *buf, size_t count);
 *
 * which return the bytes moved, 0 at end of file, or -1 on error.
 */

#ifndef MYHDL_PIPE_H
#define MYHDL_PIPE_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MYHDL_CHUNK 4096

typedef struct {
  char *s;      /* always '\0' terminated once used */
  size_t len;
  size_t cap;
} myhdl_buf;

/* Room for n more characters and the terminating '\0'. */
static void buf_reserve(myhdl_buf *b, size_t n)
{
  size_t cap = b->cap ? b->cap : MYHDL_CHUNK;
  char *s;

  if (b->s != NULL && b->len + n < b->cap)
    return;
  while (b->len + n >= cap)
    cap *= 2;
  s = realloc(b->s, cap);
  if (s == NULL) {
    fprintf(stderr, "myhdl: out of memory for a %lu byte message\n",
            (unsigned long) cap);
    abort();
  }
  b->s = s;
  b->cap = cap;
}

static void buf_clear(myhdl_buf *b)
{
  buf_reserve(b, 0);
  b->len = 0;
  b->s[0] = '\0';
}

static void buf_add(myhdl_buf *b, const char *s)
{
  size_t n = strlen(s);

  buf_reserve(b, n);
  memcpy(b->s + b->len, s, n + 1);
  b->len += n;
}

static void buf_add_int(myhdl_buf *b, long long v)
{
  char s[32];

  snprintf(s, sizeof s, "%lld", v);
  buf_add(b, s);
}

static void buf_copy(myhdl_buf *dst, const myhdl_buf *src)
{
  buf_clear(dst);
  buf_add(dst, src->s);
}

/* Send a message and its '\n'. Returns 0 on success. */
static int pipe_send(const char *msg)
{
  size_t len = strlen(msg), done = 0;
  int n;

  while (done < len) {
    n = pipe_write(msg + done, len - done);
    if (n <= 0)
      return 1;
    done += (size_t) n;
  }
  return pipe_write("\n", 1) != 1;
}

/* Receive one message, without its '\n'. Returns 0 on success, and
 * 1 when MyHDL closed the pipe or reading failed. */
static int pipe_recv(myhdl_buf *b)
{
  int n;

  buf_clear(b);
  for (;;) {
    buf_reserve(b, MYHDL_CHUNK);
    n = pipe_read(b->s + b->len, b->cap - b->len - 1);
    if (n <= 0)
      return 1;
    b->len += (size_t) n;
    b->s[b->len] = '\0';
    if (b->s[b->len - 1] == '\n') {
      b->s[--b->len] = '\0';
      return 0;
    }
  }
}

#endif
