/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_ews.h"
static void zero(void *p, size_t n) {
  unsigned char *b = p;
  for (size_t i = 0; i < n; i++)
    b[i] = 0;
}
static void copy(void *p, const void *q, size_t n) {
  unsigned char *d = p;
  const unsigned char *s = q;
  for (size_t i = 0; i < n; i++)
    d[i] = s[i];
}
static size_t length(const char *s) {
  size_t n = 0;
  while (s[n])
    n++;
  return n;
}
static int space(unsigned c) { return c == 32 || c == 9 || c == 13 || c == 10; }
static unsigned lower(unsigned c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static int equal(const unsigned char *p, size_t n, const char *s, int fold) {
  if (n != length(s))
    return 0;
  for (size_t i = 0; i < n; i++)
    if ((fold ? lower(p[i]) : p[i]) != (unsigned char)s[i])
      return 0;
  return 1;
}
static int same(const unsigned char *a, size_t an, const unsigned char *b,
                size_t bn) {
  if (an != bn)
    return 0;
  for (size_t i = 0; i < an; i++)
    if (a[i] != b[i])
      return 0;
  return 1;
}
static int append(unsigned char *p, uint32_t cap, uint32_t *n, const char *s) {
  size_t k = length(s);
  if (k > cap - *n)
    return 0;
  copy(p + *n, s, k);
  *n += (uint32_t)k;
  return 1;
}
int nse_request(uint32_t operation, void *buffer, uint32_t capacity,
                uint32_t *bytes) {
  static const char body[] =
      "<?xml version=\"1.0\" encoding=\"UTF-8\" ?>\r\n"
      "<controlPanel "
      "xmlns=\"http://www.marvell.com/schemas/controlPanel/2008/07/18\"\r\n"
      "xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\"\r\n"
      "xsi:schemaLocation=\"http://www.marvell.com/schemas/controlPanel/2008/"
      "07/18 ./controlPanel.xsd\">\r\n"
      "<revision>20080718</revision>\r\n<buttonPress>\r\n<button>cancel</"
      "button>\r\n</buttonPress>\r\n</controlPanel>\r\n\r\n";
  if (!buffer || !bytes || (operation != NSE_SERIAL && operation != NSE_CANCEL))
    return 0;
  unsigned char *p = buffer;
  uint32_t n = 0;
  char number[11];
  unsigned at = 10;
  number[10] = 0;
  uint32_t body_bytes =
               operation == NSE_CANCEL ? (uint32_t)sizeof(body) - 1 : 0,
           v = body_bytes;
  do {
    number[--at] = (char)('0' + v % 10);
    v /= 10;
  } while (v);
  if (!append(
          p, capacity, &n,
          operation == NSE_SERIAL
              ? "GET /DevMgmt/ConsumableConfigDyn.xml "
                "HTTP/1.1\r\nCONTENT-LENGTH: "
              : "POST /dev/controlPanel.xml HTTP/1.1\r\nCONTENT-LENGTH: ") ||
      !append(p, capacity, &n, number + at) ||
      !append(p, capacity, &n,
              "\r\nUSER-AGENT:hp Proxy/3.0\r\nHOST:localhost:3910\r\n\r\n") ||
      (body_bytes && !append(p, capacity, &n, body)))
    return 0;
  *bytes = n;
  return 1;
}
static int bad(struct nse_response *s, uint32_t error) {
  s->error = error;
  return NSE_INVALID;
}
void nse_response_initialize(struct nse_response *s) {
  if (s)
    zero(s, sizeof(*s));
}
static int line_end(const unsigned char *p, uint32_t n, uint32_t start,
                    uint32_t *end) {
  for (uint32_t i = start; i + 1 < n; i++)
    if (p[i] == 13 && p[i + 1] == 10) {
      *end = i;
      return 1;
    }
  return 0;
}
static int token(unsigned c) {
  return (c >= '0' && c <= '9') || (lower(c) >= 'a' && lower(c) <= 'z') ||
         c == '!' || c == '#' || c == '$' || c == '%' || c == '&' || c == 39 ||
         c == '*' || c == '+' || c == '-' || c == '.' || c == '^' || c == '_' ||
         c == '`' || c == '|' || c == '~';
}
static int header(const unsigned char *p, uint32_t start, uint32_t end,
                  uint32_t *colon, uint32_t *a, uint32_t *b) {
  if (end - start > 2048)
    return 0;
  uint32_t i = start;
  while (i < end && token(p[i]))
    i++;
  if (i == start || i == end || p[i] != ':')
    return 0;
  *colon = i;
  *a = i + 1;
  *b = end;
  for (i = *a; i < end; i++)
    if (p[i] != 9 && (p[i] < 32 || p[i] > 126))
      return 0;
  while (*a < *b && (p[*a] == 32 || p[*a] == 9))
    ++*a;
  while (*b > *a && (p[*b - 1] == 32 || p[*b - 1] == 9))
    --*b;
  return 1;
}
static int parse(struct nse_response *s) {
  const unsigned char *p = s->raw;
  uint32_t n = s->raw_bytes, end = 0, at = 0, headers = 0, cl = 0, te = 0,
           ce = 0, size = 0, xml = 0;
  if (!line_end(p, n, 0, &end))
    return n > 8192 ? bad(s, 13) : NSE_MORE;
  if (end < 13 || end > 141 ||
      !same(p, 7, (const unsigned char *)"HTTP/1.", 7) ||
      (p[7] != '0' && p[7] != '1') || p[8] != ' ' || p[9] < '1' || p[9] > '5' ||
      p[10] < '0' || p[10] > '9' || p[11] < '0' || p[11] > '9' || p[12] != ' ')
    return bad(s, 13);
  for (uint32_t i = 13; i < end; i++)
    if (p[i] < 32 || p[i] > 126)
      return bad(s, 13);
  s->status = (p[9] - '0') * 100u + (p[10] - '0') * 10u + p[11] - '0';
  at = end + 2;
  for (;;) {
    if (!line_end(p, n, at, &end))
      return n > 8192 ? bad(s, 13) : NSE_MORE;
    if (end > 8192)
      return bad(s, 13);
    if (end == at) {
      at = end + 2;
      break;
    }
    if (++headers > 64)
      return bad(s, 13);
    uint32_t colon, a, b;
    if (!header(p, at, end, &colon, &a, &b))
      return bad(s, 13);
    if (equal(p + at, colon - at, "content-length", 1)) {
      if (cl++ || a == b || b - a > 5 || (p[a] == '0' && b - a != 1))
        return bad(s, 13);
      for (uint32_t i = a; i < b; i++) {
        if (p[i] < '0' || p[i] > '9')
          return bad(s, 13);
        size = size * 10u + p[i] - '0';
      }
      if (size > NSE_LIMIT)
        return bad(s, 111);
    } else if (equal(p + at, colon - at, "transfer-encoding", 1)) {
      if (te++ || !equal(p + a, b - a, "chunked", 1))
        return bad(s, 13);
    } else if (equal(p + at, colon - at, "content-encoding", 1)) {
      if (ce++ || !equal(p + a, b - a, "identity", 1))
        return bad(s, 50);
    } else if (equal(p + at, colon - at, "content-type", 1)) {
      uint32_t e = a;
      while (e < b && p[e] != ';')
        e++;
      while (e > a && (p[e - 1] == 32 || p[e - 1] == 9))
        e--;
      xml = equal(p + a, e - a, "text/xml", 1) ||
            equal(p + a, e - a, "application/xml", 1);
    }
    at = end + 2;
  }
  s->xml = xml;
  s->body_bytes = 0;
  if (cl && te)
    return bad(s, 13);
  if (!te) {
    if (!cl)
      return bad(s, 13);
    if (n - at < size)
      return NSE_MORE;
    if (n - at != size)
      return bad(s, 13);
    copy(s->body, p + at, size);
    s->body_bytes = size;
  } else {
    for (;;) {
      if (!line_end(p, n, at, &end))
        return n - at > 2048 ? bad(s, 13) : NSE_MORE;
      if (end - at > 2048 || end == at)
        return bad(s, 13);
      size = 0;
      uint32_t i = at, digits = 0;
      for (; i < end && p[i] != ';'; i++) {
        unsigned v = p[i] >= '0' && p[i] <= '9' ? (unsigned)(p[i] - '0')
                     : lower(p[i]) >= 'a' && lower(p[i]) <= 'f'
                         ? lower(p[i]) - 'a' + 10
                         : 16;
        if (v > 15 || ++digits > 8)
          return bad(s, 13);
        size = (size << 4) | v;
      }
      if (!digits || size > NSE_LIMIT - s->body_bytes)
        return bad(s, 111);
      for (; i < end; i++)
        if (p[i] < 32 || p[i] > 126)
          return bad(s, 13);
      at = end + 2;
      if (!size) {
        unsigned trailers = 0;
        for (;;) {
          if (!line_end(p, n, at, &end))
            return n - at > 2048 ? bad(s, 13) : NSE_MORE;
          if (end == at) {
            at += 2;
            break;
          }
          uint32_t colon, a, b;
          if (++trailers > 32 || !header(p, at, end, &colon, &a, &b) ||
              equal(p + at, colon - at, "content-length", 1) ||
              equal(p + at, colon - at, "transfer-encoding", 1))
            return bad(s, 13);
          at = end + 2;
        }
        if (at != n)
          return bad(s, 13);
        break;
      }
      if (n - at < size + 2)
        return NSE_MORE;
      if (p[at + size] != 13 || p[at + size + 1] != 10)
        return bad(s, 13);
      copy(s->body + s->body_bytes, p + at, size);
      s->body_bytes += size;
      at += size + 2;
    }
  }
  s->done = 1;
  return NSE_DONE;
}
int nse_feed(struct nse_response *s, const void *data, uint32_t bytes) {
  if (!s || (!data && bytes))
    return NSE_INVALID;
  if (s->error)
    return NSE_INVALID;
  if (s->done)
    return bytes ? bad(s, 13) : NSE_DONE;
  if (bytes > NSE_LIMIT - s->raw_bytes)
    return bad(s, 111);
  copy(s->raw + s->raw_bytes, data, bytes);
  s->raw_bytes += bytes;
  return parse(s);
}
int nse_finish(struct nse_response *s) {
  return s && !s->error && s->done ? NSE_DONE : s ? bad(s, 38) : NSE_INVALID;
}

/* The two XPath namespaces acquired from ConsumableConfigDyn. Namespace
 * declarations are scoped to elements; prefixes themselves are arbitrary. */
static const char cc[] =
    "http://www.hp.com/schemas/imaging/con/ledm/consumableconfigdyn/2007/11/19";
static const char dd[] =
    "http://www.hp.com/schemas/imaging/con/dictionaries/1.0/";
struct binding {
  const unsigned char *prefix;
  uint32_t bytes;
  char uri[160];
};
struct frame {
  const unsigned char *name;
  uint32_t bytes, bindings, kind;
};
struct xml {
  const unsigned char *p;
  uint32_t n, at, depth, count, roots, ended, present, serial_bytes;
  struct binding bindings[12];
  struct frame frames[16];
  char serial[512];
};
static int name_start(unsigned c) {
  return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_';
}
static int name_char(unsigned c) {
  return name_start(c) || (c >= '0' && c <= '9') || c == '-' || c == '.' ||
         c == ':';
}
static int name(struct xml *x, uint32_t *start, uint32_t *bytes) {
  *start = x->at;
  if (x->at == x->n || !name_start(x->p[x->at]))
    return 0;
  unsigned colons = 0;
  while (x->at < x->n && name_char(x->p[x->at])) {
    if (x->p[x->at++] == ':' &&
        (++colons > 1 || x->at == x->n || !name_start(x->p[x->at])))
      return 0;
  }
  *bytes = x->at - *start;
  return *bytes <= 127 && x->p[x->at - 1] != ':';
}
static void skip(struct xml *x) {
  while (x->at < x->n && space(x->p[x->at]))
    x->at++;
}
static int match(struct xml *x, const char *s) {
  size_t n = length(s);
  return n <= x->n - x->at &&
         same(x->p + x->at, n, (const unsigned char *)s, n);
}
static int scalar(uint32_t c) {
  return c == 9 || c == 10 || c == 13 || (c >= 32 && c <= 0xd7ff) ||
         (c >= 0xe000 && c <= 0xfffd) || (c >= 0x10000 && c <= 0x10ffff);
}
static int utf8(const unsigned char *p, uint32_t n) {
  for (uint32_t i = 0; i < n;) {
    uint32_t c = p[i++], k = 0, min = 0;
    if (c < 128) {
      if (!scalar(c))
        return 0;
      continue;
    }
    if (c >= 0xc2 && c <= 0xdf) {
      c &= 31;
      k = 1;
      min = 128;
    } else if (c >= 0xe0 && c <= 0xef) {
      c &= 15;
      k = 2;
      min = 0x800;
    } else if (c >= 0xf0 && c <= 0xf4) {
      c &= 7;
      k = 3;
      min = 0x10000;
    } else
      return 0;
    if (k > n - i)
      return 0;
    while (k--) {
      if ((p[i] & 0xc0) != 0x80)
        return 0;
      c = (c << 6) | (p[i++] & 63);
    }
    if (c < min || !scalar(c))
      return 0;
  }
  return 1;
}
static int entity(const unsigned char *p, uint32_t n, uint32_t *used,
                  uint32_t *value) {
  uint32_t at = 1, c = 0;
  if (!n || p[0] != '&')
    return 0;
  while (at < n && at <= 16 && p[at] != ';')
    at++;
  if (at == n || at > 16)
    return 0;
  if (equal(p + 1, at - 1, "amp", 0))
    c = '&';
  else if (equal(p + 1, at - 1, "lt", 0))
    c = '<';
  else if (equal(p + 1, at - 1, "gt", 0))
    c = '>';
  else if (equal(p + 1, at - 1, "quot", 0))
    c = '"';
  else if (equal(p + 1, at - 1, "apos", 0))
    c = 39;
  else {
    uint32_t i = 1, base = 10;
    if (i == at || p[i++] != '#')
      return 0;
    if (i < at && p[i] == 'x') {
      i++;
      base = 16;
    }
    if (i == at)
      return 0;
    for (; i < at; i++) {
      uint32_t v = p[i] >= '0' && p[i] <= '9' ? (unsigned)(p[i] - '0')
                   : base == 16 && lower(p[i]) >= 'a' && lower(p[i]) <= 'f'
                       ? lower(p[i]) - 'a' + 10
                       : 16;
      if (v >= base || c > (0x10ffffu - v) / base)
        return 0;
      c = c * base + v;
    }
  }
  if (!scalar(c))
    return 0;
  *value = c;
  *used = at + 1;
  return 1;
}
static int text(struct xml *x, const unsigned char *p, uint32_t n, int capture,
                char *out, uint32_t cap) {
  uint32_t count = 0;
  for (uint32_t i = 0; i < n;) {
    uint32_t c = p[i++], used = 0;
    if (c == '&') {
      if (!entity(p + i - 1, n - i + 1, &used, &c))
        return 0;
      i += used - 1;
    }
    if (capture) {
      /* A serial is converted by a narrow decimal routine. Non-ASCII text
       * stops that conversion, as a valid non-digit, without inventing bytes.
       */
      if (x->serial_bytes >= sizeof(x->serial) - 1)
        return 0;
      x->serial[x->serial_bytes++] = (char)(c < 128 ? c : 127);
    }
    if (out) {
      if (c >= 128 || count + 1 >= cap)
        return 0;
      out[count++] = (char)c;
    }
  }
  if (out)
    out[count] = 0;
  return 1;
}
static const char *uri(struct xml *x, const unsigned char *p, uint32_t n,
                       uint32_t *local) {
  uint32_t prefix = 0;
  *local = 0;
  for (uint32_t i = 0; i < n; i++)
    if (p[i] == ':') {
      prefix = i;
      *local = i + 1;
      break;
    }
  if (prefix == 3 && same(p, 3, (const unsigned char *)"xml", 3))
    return "http://www.w3.org/XML/1998/namespace";
  for (uint32_t i = x->count; i > 0; i--)
    if (same(p, prefix, x->bindings[i - 1].prefix, x->bindings[i - 1].bytes))
      return x->bindings[i - 1].uri;
  return *local ? NULL : "";
}
static uint32_t decimal(const char *p, uint32_t n) {
  uint32_t i = 0, value = 0;
  while (i < n && space((unsigned char)p[i]))
    i++;
  int negative = i < n && p[i] == '-';
  if (i < n && (p[i] == '-' || p[i] == '+'))
    i++;
  uint32_t limit = negative ? UINT32_C(2147483648) : INT32_MAX;
  for (; i < n && p[i] >= '0' && p[i] <= '9'; i++) {
    unsigned v = (unsigned)(p[i] - '0');
    value = value > (limit - v) / 10u ? limit : value * 10u + v;
  }
  return negative ? 0u - value : value;
}
static int declaration(struct xml *x) {
  unsigned fields = 0;
  while (!match(x, "?>")) {
    uint32_t previous = x->at;
    skip(x);
    if (previous == x->at)
      return 0;
    if (match(x, "?>"))
      break;
    uint32_t a, n;
    if (!name(x, &a, &n))
      return 0;
    skip(x);
    if (x->at == x->n || x->p[x->at++] != '=')
      return 0;
    skip(x);
    if (x->at == x->n || (x->p[x->at] != '"' && x->p[x->at] != 39))
      return 0;
    unsigned q = x->p[x->at++];
    uint32_t v = x->at;
    while (x->at < x->n && x->p[x->at] != q)
      x->at++;
    if (x->at == x->n)
      return 0;
    uint32_t vn = x->at - v;
    x->at++;
    if (!fields && equal(x->p + a, n, "version", 0) &&
        equal(x->p + v, vn, "1.0", 0))
      fields = 1;
    else if (fields == 1 && equal(x->p + a, n, "encoding", 0) &&
             equal(x->p + v, vn, "utf-8", 1))
      fields = 2;
    else if ((fields == 1 || fields == 2) &&
             equal(x->p + a, n, "standalone", 0) &&
             (equal(x->p + v, vn, "yes", 0) || equal(x->p + v, vn, "no", 0)))
      fields = 3;
    else
      return 0;
  }
  if (!fields)
    return 0;
  x->at += 2;
  return 1;
}
int nse_serial(const struct nse_response *s, uint32_t *value,
               uint32_t *present) {
  if (!s || !value || !present || !s->done || s->error || s->status != 200 ||
      !s->xml)
    return 0;
  struct xml x;
  zero(&x, sizeof(x));
  x.p = s->body;
  x.n = s->body_bytes;
  if (!utf8(x.p, x.n))
    return 0;
  if (x.n >= 3 && x.p[0] == 0xef && x.p[1] == 0xbb && x.p[2] == 0xbf)
    x.at = 3;
  while (x.at < x.n) {
    if (x.p[x.at] != '<') {
      uint32_t start = x.at;
      while (x.at < x.n && x.p[x.at] != '<') {
        if (match(&x, "]]>"))
          return 0;
        x.at++;
      }
      if (!x.depth) {
        for (uint32_t i = start; i < x.at; i++)
          if (!space(x.p[i]))
            return 0;
      } else if (!text(&x, x.p + start, x.at - start,
                       x.frames[x.depth - 1].kind == 2, NULL, 0))
        return 0;
      continue;
    }
    if (match(&x, "<!--")) {
      x.at += 4;
      while (x.at < x.n && !match(&x, "--"))
        x.at++;
      if (!match(&x, "-->"))
        return 0;
      x.at += 3;
      continue;
    }
    if (match(&x, "<?")) {
      x.at += 2;
      uint32_t start, n;
      if (!name(&x, &start, &n))
        return 0;
      if (equal(x.p + start, n, "xml", 1)) {
        if (!equal(x.p + start, n, "xml", 0) || x.roots || x.depth ||
            (start != 2 && !(start == 5 && x.p[0] == 0xef && x.p[1] == 0xbb &&
                             x.p[2] == 0xbf)) ||
            !declaration(&x))
          return 0;
        continue;
      }
      if (!match(&x, "?>") && (x.at == x.n || !space(x.p[x.at])))
        return 0;
      while (x.at < x.n && !match(&x, "?>"))
        x.at++;
      if (x.at == x.n)
        return 0;
      x.at += 2;
      continue;
    }
    if (match(&x, "<![CDATA[")) {
      if (!x.depth)
        return 0;
      x.at += 9;
      uint32_t start = x.at;
      while (x.at < x.n && !match(&x, "]]>"))
        x.at++;
      if (x.at == x.n)
        return 0;
      if (x.frames[x.depth - 1].kind == 2) {
        if (x.at - start >= sizeof(x.serial) - x.serial_bytes)
          return 0;
        for (uint32_t i = start; i < x.at; i++)
          x.serial[x.serial_bytes++] = (char)(x.p[i] < 128 ? x.p[i] : 127);
      }
      x.at += 3;
      continue;
    }
    if (match(&x, "<!"))
      return 0;
    if (match(&x, "</")) {
      x.at += 2;
      uint32_t start, n;
      if (!x.depth || !name(&x, &start, &n))
        return 0;
      skip(&x);
      struct frame *f = &x.frames[x.depth - 1];
      if (x.at == x.n || x.p[x.at++] != '>' ||
          !same(x.p + start, n, f->name, f->bytes))
        return 0;
      x.count = f->bindings;
      x.depth--;
      if (!x.depth)
        x.ended = 1;
      continue;
    }
    if (x.ended || x.depth == 16 ||
        (x.depth && x.frames[x.depth - 1].kind == 2))
      return 0;
    x.at++;
    uint32_t start, n;
    if (!name(&x, &start, &n))
      return 0;
    uint32_t before = x.count, attributes = 0;
    const unsigned char *names[16];
    uint32_t sizes[16];
    int empty = 0;
    for (;;) {
      uint32_t prev = x.at;
      skip(&x);
      if (match(&x, "/>")) {
        x.at += 2;
        empty = 1;
        break;
      }
      if (match(&x, ">")) {
        x.at++;
        break;
      }
      uint32_t a, an;
      if (prev == x.at || attributes == 16 || !name(&x, &a, &an))
        return 0;
      for (uint32_t i = 0; i < attributes; i++)
        if (same(x.p + a, an, names[i], sizes[i]))
          return 0;
      names[attributes] = x.p + a;
      sizes[attributes++] = an;
      skip(&x);
      if (x.at == x.n || x.p[x.at++] != '=')
        return 0;
      skip(&x);
      if (x.at == x.n || (x.p[x.at] != '"' && x.p[x.at] != 39))
        return 0;
      unsigned quote = x.p[x.at++];
      uint32_t v = x.at;
      while (x.at < x.n && x.p[x.at] != quote) {
        if (x.p[x.at] == '<')
          return 0;
        x.at++;
      }
      if (x.at == x.n)
        return 0;
      uint32_t vn = x.at - v;
      x.at++;
      int ns = equal(x.p + a, an, "xmlns", 0) ||
               (an > 6 && same(x.p + a, 6, (const unsigned char *)"xmlns:", 6));
      if (ns) {
        if (x.count == 12)
          return 0;
        struct binding *b = &x.bindings[x.count++];
        b->prefix = x.p + a + (an == 5 ? 0 : 6);
        b->bytes = an == 5 ? 0 : an - 6;
        if (equal(b->prefix, b->bytes, "xmlns", 0) ||
            !text(&x, x.p + v, vn, 0, b->uri, sizeof(b->uri)))
          return 0;
        if ((b->bytes && !b->uri[0]) ||
            equal((const unsigned char *)b->uri, length(b->uri),
                  "http://www.w3.org/2000/xmlns/", 0))
          return 0;
        int xml_prefix = equal(b->prefix, b->bytes, "xml", 0);
        int xml_uri = equal((const unsigned char *)b->uri, length(b->uri),
                            "http://www.w3.org/XML/1998/namespace", 0);
        if (xml_prefix != xml_uri)
          return 0;
      } else if (!text(&x, x.p + v, vn, 0, NULL, 0))
        return 0;
    }
    /* Resolve attribute prefixes after all declarations on this element;
     * reject duplicate expanded names, including two different prefixes. */
    for (uint32_t i = 0; i < attributes; i++) {
      if (equal(names[i], sizes[i], "xmlns", 0) ||
          (sizes[i] > 6 &&
           same(names[i], 6, (const unsigned char *)"xmlns:", 6)))
        continue;
      uint32_t li = 0;
      const char *ui = uri(&x, names[i], sizes[i], &li);
      if (!ui)
        return 0;
      if (!li)
        ui = "";
      for (uint32_t j = 0; j < i; j++) {
        if (equal(names[j], sizes[j], "xmlns", 0) ||
            (sizes[j] > 6 &&
             same(names[j], 6, (const unsigned char *)"xmlns:", 6)))
          continue;
        uint32_t lj = 0;
        const char *uj = uri(&x, names[j], sizes[j], &lj);
        if (!uj)
          return 0;
        if (!lj)
          uj = "";
        if (same(names[i] + li, sizes[i] - li, names[j] + lj, sizes[j] - lj) &&
            same((const unsigned char *)ui, length(ui),
                 (const unsigned char *)uj, length(uj)))
          return 0;
      }
    }
    uint32_t local = 0;
    const char *u = uri(&x, x.p + start, n, &local);
    if (!u)
      return 0;
    uint32_t kind = 0;
    if (equal(x.p + start + local, n - local, "ConsumableInfo", 0) &&
        equal((const unsigned char *)u, length(u), cc, 0))
      kind = 1;
    if (!x.present && x.depth && x.frames[x.depth - 1].kind == 1 &&
        equal(x.p + start + local, n - local, "SerialNumber", 0) &&
        equal((const unsigned char *)u, length(u), dd, 0)) {
      kind = 2;
      x.present = 1;
    }
    if (!x.depth && ++x.roots != 1)
      return 0;
    if (empty) {
      x.count = before;
      if (!x.depth)
        x.ended = 1;
    } else
      x.frames[x.depth++] = (struct frame){x.p + start, n, before, kind};
  }
  if (x.depth || x.roots != 1)
    return 0;
  *present = x.present;
  *value = x.present ? decimal(x.serial, x.serial_bytes) : 0;
  return 1;
}
int nse_run(struct nse_exchange *s, const struct nse_transport *t,
            uint32_t operation) {
  if (!s || !t || !t->write || !t->read || s->attempted)
    return 0;
  s->attempted = 1;
  s->operation = operation;
  nse_response_initialize(&s->response);
  if (!nse_request(operation, s->request, sizeof(s->request),
                   &s->request_bytes)) {
    s->error = 87;
    return 0;
  }
  s->written = 0;
  int result = t->write(t->context, s->request, s->request_bytes, &s->written);
  s->write_returned = 1;
  s->write_ok = result > 0;
  if (result <= 0 || s->written != s->request_bytes) {
    s->error = result < 0 ? 997 : 29;
    return 0;
  }
  for (unsigned i = 0; i < 256; i++) {
    uint32_t n = 0;
    result = t->read(t->context, s->packet, sizeof(s->packet), &n);
    s->read_calls++;
    if (result <= 0 || !n || n > sizeof(s->packet)) {
      s->error = result < 0 ? 997 : n > sizeof(s->packet) ? 111 : 38;
      return 0;
    }
    s->read_bytes += n;
    result = nse_feed(&s->response, s->packet, n);
    if (result < 0) {
      s->error = s->response.error;
      return 0;
    }
    if (result == NSE_DONE) {
      if (s->response.status == 200 ||
          (operation == NSE_CANCEL && s->response.status == 202))
        return 1;
      s->error = 12152;
      return 0;
    }
  }
  s->error = 1460;
  return 0;
}
