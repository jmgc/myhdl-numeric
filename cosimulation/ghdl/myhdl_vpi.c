/*
 * MyHDL cosimulation VPI module for GHDL (VHDL).
 *
 * VHDL has no user system tasks, so instead of $from_myhdl/$to_myhdl
 * this module discovers the signals itself: at start of simulation it
 * walks the ports of the top-level entity.
 *
 *   in ports           -> driven by MyHDL  ("FROM" list)
 *   out / inout ports  -> sent to MyHDL    ("TO" list)
 *
 * The pipe protocol and the scheduling algorithm are the same as in the
 * Verilog modules (cosimulation/modelsim/myhdl_vpi.c), so the Python
 * side (myhdl/_Cosimulation.py) is unchanged.
 *
 * Time: one MyHDL time unit is MYHDL_GHDL_SCALE simulator units
 * (vpiSimTime, femtoseconds in GHDL). MyHDL delta cycles are mapped to
 * single femtosecond steps, as the Verilog modules map them to single
 * picoseconds. Default scale is 1000000 (1 MyHDL unit = 1 ns).
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <unistd.h>
#include <errno.h>
#include <assert.h>

#include "vpi_user.h"

typedef unsigned long long myhdl_time64_t;

static int rpipe;
static int wpipe;

static int pipe_read(void *buf, size_t count)
{
  ssize_t n;

  do {
    n = read(rpipe, buf, count);
  } while (n < 0 && errno == EINTR);
  return (int) n;
}

static int pipe_write(const void *buf, size_t count)
{
  ssize_t n;

  do {
    n = write(wpipe, buf, count);
  } while (n < 0 && errno == EINTR);
  return (int) n;
}

#include "../myhdl_pipe.h"

static vpiHandle *from_handles = NULL;
static int *from_sizes = NULL;
static int n_from = 0;

static vpiHandle *to_handles = NULL;
static int *to_sizes = NULL;
static char **to_last = NULL;    /* last value sent, hex string */
static int n_to = 0;

/* the message being sent or received, and a copy of the last one
 * received, which holds the values for the delta callback */
static myhdl_buf buf;
static myhdl_buf bufcp;
static myhdl_buf hexval;         /* a value as a hex string */
static myhdl_buf binval;         /* a value as a binary string */

static myhdl_time64_t scale = 1000000;
static myhdl_time64_t myhdl_time;
static myhdl_time64_t pli_time;
static myhdl_time64_t delta;

static PLI_INT32 readonly_callback(p_cb_data cb_data);
static PLI_INT32 delay_callback(p_cb_data cb_data);
static PLI_INT32 delta_callback(p_cb_data cb_data);

static void abort_sim(const char *msg)
{
  if (msg)
    vpi_printf("%s\n", msg);
  vpi_control(vpiFinish, 1);
}

static myhdl_time64_t timestruct_to_time(const s_vpi_time *ts)
{
  myhdl_time64_t ti = ts->high;
  ti <<= 32;
  ti += ts->low & 0xffffffff;
  return ti;
}

static void register_cb(PLI_INT32 reason, PLI_INT32 (*rtn)(p_cb_data),
                        myhdl_time64_t t)
{
  s_cb_data cb_data_s;
  s_vpi_time time_s;
  vpiHandle cb_h;

  time_s.type = vpiSimTime;
  time_s.high = (PLI_UINT32) (t >> 32);
  time_s.low = (PLI_UINT32) (t & 0xffffffff);
  cb_data_s.reason = reason;
  cb_data_s.user_data = NULL;
  cb_data_s.cb_rtn = rtn;
  cb_data_s.obj = NULL;
  cb_data_s.time = &time_s;
  cb_data_s.value = NULL;
  cb_h = vpi_register_cb(&cb_data_s);
  if (cb_h)
    vpi_free_object(cb_h);
}

/* GHDL reports identifiers in lower case; MyHDL names are matched as is. */
static const char *port_name(vpiHandle h)
{
  return vpi_get_str(vpiName, h);
}

/* Read a signal as a binary string and convert it to the hex string
 * format the MyHDL side expects. Any 'Z' -> "z", any other non-0/1
 * (U, X, W, -, ...) -> "x".  The result is left in hexval. */
static void get_hex(vpiHandle h)
{
  s_vpi_value v;
  const char *b;
  char *out;
  int len, i, nibble, k, o;
  int has_z = 0, has_x = 0;

  v.format = vpiBinStrVal;
  vpi_get_value(h, &v);
  b = v.value.str;
  len = (int) strlen(b);
  buf_clear(&hexval);
  buf_reserve(&hexval, (size_t) len / 4 + 1);
  out = hexval.s;
  for (i = 0; i < len; i++) {
    char c = b[i];
    if (c == 'Z' || c == 'z')
      has_z = 1;
    else if (c != '0' && c != '1' && c != 'H' && c != 'L' && c != 'h' && c != 'l')
      has_x = 1;
  }
  if (has_x) { strcpy(out, "x"); hexval.len = 1; return; }
  if (has_z) { strcpy(out, "z"); hexval.len = 1; return; }

  /* group bits in nibbles from the LSB (right end) */
  o = 0;
  k = len % 4 ? len % 4 : 4;
  i = 0;
  while (i < len) {
    nibble = 0;
    for (; k > 0; k--, i++) {
      char c = b[i];
      nibble = (nibble << 1) | (c == '1' || c == 'H' || c == 'h');
    }
    out[o++] = "0123456789abcdef"[nibble];
    k = 4;
  }
  if (o == 0)
    out[o++] = '0';
  out[o] = '\0';
  hexval.len = (size_t) o;
}

/* Drive a signal from a MyHDL hex string. */
static void put_hex(vpiHandle h, int size, const char *hex)
{
  s_vpi_value v;
  int i, hl = (int) strlen(hex);

  buf_clear(&binval);
  buf_reserve(&binval, (size_t) size);
  for (i = 0; i < size; i++) {
    /* bit (size-1-i) of the value */
    int bit = size - 1 - i;
    int ci = hl - 1 - bit / 4;
    int nib = 0;
    if (ci >= 0) {
      char c = (char) tolower((unsigned char) hex[ci]);
      nib = isdigit((unsigned char) c) ? c - '0' : c - 'a' + 10;
    }
    binval.s[i] = (nib >> (bit % 4)) & 1 ? '1' : '0';
  }
  binval.s[size] = '\0';
  binval.len = (size_t) size;
  v.format = vpiBinStrVal;
  v.value.str = binval.s;
  vpi_put_value(h, &v, NULL, vpiNoDelay);
}

static int init_pipes(void)
{
  char *w, *r, *s;

  if ((w = getenv("MYHDL_TO_PIPE")) == NULL) {
    abort_sim("ERROR: no write pipe to myhdl");
    return 1;
  }
  if ((r = getenv("MYHDL_FROM_PIPE")) == NULL) {
    abort_sim("ERROR: no read pipe from myhdl");
    return 1;
  }
  wpipe = atoi(w);
  rpipe = atoi(r);
  if ((s = getenv("MYHDL_GHDL_SCALE")) != NULL)
    scale = strtoull(s, NULL, 10);
  if (scale < 2) {
    abort_sim("ERROR: MYHDL_GHDL_SCALE must be at least 2");
    return 1;
  }
  return 0;
}

static int handshake(const char *msg)
{
  return pipe_send(msg) || pipe_recv(&buf);
}

/* Make room for one more port in a list of n. */
static int grow_ports(vpiHandle **handles, int **sizes, char ***last, int n)
{
  void *p;

  if ((p = realloc(*handles, (n + 1) * sizeof **handles)) == NULL)
    return 1;
  *handles = p;
  if ((p = realloc(*sizes, (n + 1) * sizeof **sizes)) == NULL)
    return 1;
  *sizes = p;
  if (last != NULL) {
    if ((p = realloc(*last, (n + 1) * sizeof **last)) == NULL)
      return 1;
    *last = p;
  }
  return 0;
}

static PLI_INT32 start_callback(p_cb_data cb_data)
{
  vpiHandle top_iter, top, port_iter, port;

  (void) cb_data;
  if (init_pipes())
    return 0;

  top_iter = vpi_iterate(vpiModule, NULL);
  if (top_iter == NULL || (top = vpi_scan(top_iter)) == NULL) {
    abort_sim("ERROR: myhdl: no top-level entity");
    return 0;
  }

  port_iter = vpi_iterate(vpiPort, top);
  while (port_iter != NULL && (port = vpi_scan(port_iter)) != NULL) {
    int dir = vpi_get(vpiDirection, port);
    int size = vpi_get(vpiSize, port);
    if (size <= 0)
      size = 1;
    if (dir == vpiInput) {
      if (grow_ports(&from_handles, &from_sizes, NULL, n_from)) {
        abort_sim("ERROR: myhdl: out of memory");
        return 0;
      }
      from_handles[n_from] = port;
      from_sizes[n_from++] = size;
    } else {
      if (grow_ports(&to_handles, &to_sizes, &to_last, n_to)) {
        abort_sim("ERROR: myhdl: out of memory");
        return 0;
      }
      to_handles[n_to] = port;
      to_sizes[n_to] = size;
      to_last[n_to++] = NULL;
    }
  }

  buf_clear(&buf);
  buf_add(&buf, "FROM 0 ");
  for (int i = 0; i < n_from; i++) {
    buf_add(&buf, port_name(from_handles[i]));
    buf_add(&buf, " ");
    buf_add_int(&buf, from_sizes[i]);
    buf_add(&buf, " ");
  }
  if (handshake(buf.s)) {
    abort_sim("Info: MyHDL simulator down");
    return 0;
  }

  buf_clear(&buf);
  buf_add(&buf, "TO 0 ");
  for (int i = 0; i < n_to; i++) {
    buf_add(&buf, port_name(to_handles[i]));
    buf_add(&buf, " ");
    buf_add_int(&buf, to_sizes[i]);
    buf_add(&buf, " ");
  }
  if (handshake(buf.s)) {
    abort_sim("ABORT from myhdl TO handshake");
    return 0;
  }

  pli_time = 0;
  delta = 0;
  /* GHDL does not run a cbReadOnlySynch registered before simulation
   * starts at time 0: enter the time-0 cycle first, then register. */
  register_cb(cbAfterDelay, delay_callback, 0);
  return 0;
}

static PLI_INT32 readonly_callback(p_cb_data cb_data)
{
  s_vpi_time sim_time_s;
  myhdl_time64_t sim_time, delay;
  static int start_flag = 1;

  (void) cb_data;
  if (start_flag) {
    start_flag = 0;
    if (handshake("START")) {
      abort_sim("ABORT from RO cb at start-up");
      return 0;
    }
  }

  sim_time_s.type = vpiSimTime;
  vpi_get_time(NULL, &sim_time_s);
  sim_time = timestruct_to_time(&sim_time_s);
  if (sim_time != pli_time * scale + delta) {
    vpi_printf("myhdl: time mismatch: sim %llu, expected %llu\n",
               sim_time, pli_time * scale + delta);
  }

  buf_clear(&buf);
  buf_add_int(&buf, (long long) pli_time);
  buf_add(&buf, " ");
  for (int i = 0; i < n_to; i++) {
    get_hex(to_handles[i]);
    if (to_last[i] == NULL || strcmp(to_last[i], hexval.s) != 0) {
      free(to_last[i]);
      to_last[i] = strdup(hexval.s);
      buf_add(&buf, port_name(to_handles[i]));
      buf_add(&buf, " ");
      buf_add(&buf, hexval.s);
      buf_add(&buf, " ");
    }
  }

  if (pipe_send(buf.s) || pipe_recv(&buf)) {
    vpi_control(vpiFinish, 1);
    return 0;
  }
  buf_copy(&bufcp, &buf);

  myhdl_time = strtoull(strtok(buf.s, " "), NULL, 10);
  assert(myhdl_time >= pli_time);
  delay = (myhdl_time - pli_time) * scale;
  if (delay > 0) {
    assert(delay > delta);
    delay -= delta;
    delta = 0;
    pli_time = myhdl_time;
    register_cb(cbAfterDelay, delay_callback, delay);
  } else {
    delta++;
    if (delta >= scale) {
      abort_sim("ERROR: myhdl: too many delta cycles in one time step");
      return 0;
    }
  }
  return 0;
}

static PLI_INT32 delay_callback(p_cb_data cb_data)
{
  (void) cb_data;
  register_cb(cbReadOnlySynch, readonly_callback, 0);
  register_cb(cbAfterDelay, delta_callback, 1);
  return 0;
}

static PLI_INT32 delta_callback(p_cb_data cb_data)
{
  char *tok;
  int i = 0;

  (void) cb_data;
  if (delta == 0)
    return 0;

  strtok(bufcp.s, " ");  /* skip time */
  while ((tok = strtok(NULL, " ")) != NULL && i < n_from) {
    put_hex(from_handles[i], from_sizes[i], tok);
    i++;
  }

  register_cb(cbReadOnlySynch, readonly_callback, 0);
  register_cb(cbAfterDelay, delta_callback, 1);
  return 0;
}

static void myhdl_register(void)
{
  s_cb_data cb_data_s;
  vpiHandle cb_h;

  cb_data_s.reason = cbStartOfSimulation;
  cb_data_s.cb_rtn = start_callback;
  cb_data_s.obj = NULL;
  cb_data_s.time = NULL;
  cb_data_s.value = NULL;
  cb_data_s.user_data = NULL;
  cb_h = vpi_register_cb(&cb_data_s);
  if (cb_h)
    vpi_free_object(cb_h);
}

void (*vlog_startup_routines[])(void) = {
  myhdl_register,
  0
};
