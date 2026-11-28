/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_ews.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct nse_response response;
static struct nse_exchange exchange;
#define NS                                                                     \
  " xmlns:c=\"http://www.hp.com/schemas/imaging/con/ledm/consumableconfigdyn/" \
  "2007/11/19\" "                                                              \
  "xmlns:d=\"http://www.hp.com/schemas/imaging/con/dictionaries/1.0/\""
#define START "<root" NS "><c:ConsumableInfo><d:SerialNumber>"
#define END "</d:SerialNumber></c:ConsumableInfo></root>"
static unsigned char raw[NSE_LIMIT + 1];
static uint32_t framed(const char *xml) {
  int n = snprintf((char *)raw, sizeof(raw),
                   "HTTP/1.1 200 OK\r\nContent-Type: "
                   "text/xml\r\nContent-Length: %zu\r\n\r\n%s",
                   strlen(xml), xml);
  assert(n > 0 && (size_t)n < sizeof(raw));
  return (uint32_t)n;
}
static int decode(const unsigned char *p, uint32_t n, uint32_t step) {
  nse_response_initialize(&response);
  int r = 0;
  for (uint32_t i = 0; i < n;) {
    uint32_t count = n - i < step ? n - i : step;
    r = nse_feed(&response, p + i, count);
    i += count;
    if (r < 0)
      break;
    if (i < n)
      assert(r == NSE_MORE);
  }
  return r;
}
static void xml_test(const char *xml, int accepted, uint32_t present,
                     uint32_t value) {
  uint32_t n = framed(xml);
  assert(decode(raw, n, 7) == NSE_DONE);
  uint32_t got = 123, found = 123;
  int r = nse_serial(&response, &got, &found);
  assert(r == accepted);
  if (r)
    assert(got == value && found == present);
}
static struct {
  unsigned writes, reads, write_fail, write_short, read_fail, read_unknown,
      read_zero, read_over, fragments;
  uint32_t length, at;
} f;
static int write_request(void *ctx, const void *p, uint32_t n,
                         uint32_t *actual) {
  assert(ctx == &f && p && n);
  f.writes++;
  *actual = f.write_short ? n - 1 : n;
  return f.write_fail ? 0 : 1;
}
static int read_reply(void *ctx, void *p, uint32_t n, uint32_t *actual) {
  assert(ctx == &f && p && n == 4096);
  f.reads++;
  if (f.read_fail)
    return 0;
  if (f.read_unknown)
    return -1;
  if (f.read_zero) {
    *actual = 0;
    return 1;
  }
  if (f.read_over) {
    *actual = n + 1;
    return 1;
  }
  uint32_t k = f.length - f.at;
  if (k > n)
    k = n;
  if (f.fragments && k > 1)
    k = 1;
  memcpy(p, raw + f.at, k);
  f.at += k;
  *actual = k;
  return 1;
}
int main(int argc, char **argv) {
  assert(argc >= 2);
  const char *which = argv[1];
  if (!strcmp(which, "request-files")) {
    assert(argc == 4);
    for (unsigned i = 0; i < 2; i++) {
      uint32_t n = 0;
      assert(nse_request(i ? NSE_CANCEL : NSE_SERIAL, raw, sizeof(raw), &n));
      FILE *fp = fopen(argv[i + 2], "wbx");
      assert(fp);
      assert(fwrite(raw, 1, n, fp) == n && fclose(fp) == 0);
    }
    return 0;
  }
  if (!strcmp(which, "file")) {
    assert(argc == 4);
    FILE *fp = fopen(argv[2], "rb");
    assert(fp);
    size_t n = fread(raw, 1, sizeof(raw), fp);
    assert(!ferror(fp) && feof(fp));
    assert(!fclose(fp));
    int result = decode(raw, (uint32_t)n, (uint32_t)strtoul(argv[3], NULL, 10));
    uint32_t value = 0, present = 0;
    int serial =
        result == NSE_DONE ? nse_serial(&response, &value, &present) : 0;
    printf("{\"result\":%d,\"status\":%u,\"body_bytes\":%u,\"serial_ok\":%d,"
           "\"present\":%u,\"value\":%u}\n",
           result, response.status, response.body_bytes, serial, present,
           value);
    return 0;
  }
  if (!strcmp(which, "requests")) {
    uint32_t n = 0;
    assert(nse_request(NSE_SERIAL, raw, sizeof(raw), &n));
    static const char expected[] =
        "GET /DevMgmt/ConsumableConfigDyn.xml HTTP/1.1\r\nCONTENT-LENGTH: "
        "0\r\nUSER-AGENT:hp Proxy/3.0\r\nHOST:localhost:3910\r\n\r\n";
    assert(n == sizeof(expected) - 1 && !memcmp(raw, expected, n));
    assert(nse_request(NSE_CANCEL, raw, sizeof(raw), &n));
    raw[n] = 0;
    assert(strstr((char *)raw, "POST /dev/controlPanel.xml HTTP/1.1\r\n") ==
           (char *)raw);
    char *end = strstr((char *)raw, "\r\n\r\n");
    assert(end && strstr(end + 4, "<button>cancel</button>"));
    assert((unsigned)strtoul(strstr((char *)raw, "CONTENT-LENGTH: ") + 16, NULL,
                             10) == strlen(end + 4));
    assert(!nse_request(NSE_CANCEL, raw, n - 1, &n) &&
           !nse_request(3, raw, sizeof(raw), &n));
  } else if (!strncmp(which, "xml-", 4)) {
    if (!strcmp(which, "xml-normal"))
      xml_test(START "12345" END, 1, 1, 12345);
    else if (!strcmp(which, "xml-zero"))
      xml_test(START "nonnumeric" END, 1, 1, 0);
    else if (!strcmp(which, "xml-negative"))
      xml_test(START " -123tail" END, 1, 1, 0u - 123u);
    else if (!strcmp(which, "xml-saturation")) {
      xml_test(START "99999999999999999999999999" END, 1, 1, INT32_MAX);
      xml_test(START "-99999999999999999999999999" END, 1, 1,
               UINT32_C(2147483648));
    } else if (!strcmp(which, "xml-entities"))
      xml_test(START "&#49;&#x32;3&lt;4" END, 1, 1, 123);
    else if (!strcmp(which, "xml-cdata"))
      xml_test(START "<![CDATA[42]]><!--ok--><?p data?>7" END, 1, 1, 427);
    else if (!strcmp(which, "xml-declaration")) {
      xml_test("<?xml version='1.0' encoding='UTF-8' standalone='no'?>" START
               "5" END,
               1, 1, 5);
      xml_test("\xef\xbb\xbf<?xml version='1.0'?>" START "5" END, 1, 1, 5);
    } else if (!strcmp(which, "xml-default-ns"))
      xml_test("<ConsumableInfo "
               "xmlns='http://www.hp.com/schemas/imaging/con/ledm/"
               "consumableconfigdyn/2007/11/19'><SerialNumber "
               "xmlns='http://www.hp.com/schemas/imaging/con/dictionaries/1.0/"
               "'>51</SerialNumber></ConsumableInfo>",
               1, 1, 51);
    else if (!strcmp(which, "xml-first"))
      xml_test("<root" NS "><c:ConsumableInfo><d:SerialNumber>0</"
                          "d:SerialNumber><d:SerialNumber>999</"
                          "d:SerialNumber></c:ConsumableInfo></root>",
               1, 1, 0);
    else if (!strcmp(which, "xml-rebound"))
      xml_test("<root" NS
               "><c:ConsumableInfo><d:SerialNumber "
               "xmlns:d='wrong'>99</d:SerialNumber><d:SerialNumber>123</"
               "d:SerialNumber></c:ConsumableInfo></root>",
               1, 1, 123);
    else if (!strcmp(which, "xml-missing"))
      xml_test("<root" NS "><SerialNumber>1</SerialNumber><d:SerialNumber>2</"
                          "d:SerialNumber><c:ConsumableInfo/></root>",
               1, 0, 0);
    else if (!strcmp(which, "xml-bad-close"))
      xml_test(START "1</d:serialnumber></c:ConsumableInfo></root>", 0, 0, 0);
    else if (!strcmp(which, "xml-undeclared")) {
      xml_test("<r a:x='1'/>", 0, 0, 0);
      xml_test("<a:r/>", 0, 0, 0);
    } else if (!strcmp(which, "xml-bad-entity")) {
      xml_test(START "&unknown;" END, 0, 0, 0);
      xml_test(START "&#0;" END, 0, 0, 0);
    } else if (!strcmp(which, "xml-duplicate")) {
      xml_test("<r a='1' a='2'/>", 0, 0, 0);
      xml_test("<r xmlns:a='same' xmlns:b='same' a:k='1' b:k='2'/>", 0, 0, 0);
    } else if (!strcmp(which, "xml-dtd"))
      xml_test("<!DOCTYPE r [<!ENTITY a SYSTEM 'file:///not-read'>]><r/>", 0, 0,
               0);
    else if (!strcmp(which, "xml-nested-serial"))
      xml_test(START "1<r/>2" END, 0, 0, 0);
    else if (!strcmp(which, "xml-bad-utf8")) {
      xml_test(START "\xc0\xaf" END, 0, 0, 0);
      xml_test(START "\xed\xa0\x80" END, 0, 0, 0);
    } else if (!strcmp(which, "xml-bad-declaration")) {
      xml_test("<?xml whatever?>" START "1" END, 0, 0, 0);
      xml_test("<?xml version='1.0' encoding='UTF-16'?>" START "1" END, 0, 0,
               0);
    } else if (!strcmp(which, "xml-extra-root"))
      xml_test("<r/><r/>", 0, 0, 0);
    else if (!strcmp(which, "xml-depth")) {
      char xml[200] = {0};
      for (unsigned i = 0; i < 17; i++)
        strcat(xml, "<r>");
      for (unsigned i = 0; i < 17; i++)
        strcat(xml, "</r>");
      xml_test(xml, 0, 0, 0);
    } else
      assert(0);
  } else if (!strncmp(which, "http-", 5)) {
    const char *body = "test",
               *head = "HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\n";
    int expected = NSE_INVALID;
    if (!strcmp(which, "http-split")) {
      uint32_t n = framed(START "777" END);
      for (uint32_t i = 1; i <= n; i++) {
        assert(decode(raw, n, i) == NSE_DONE);
        assert(nse_finish(&response) == NSE_DONE);
      }
      for (uint32_t i = 0; i < n; i++) {
        assert(decode(raw, i, 3) == NSE_MORE);
        assert(nse_finish(&response) == NSE_INVALID);
      }
      goto done;
    } else if (!strcmp(which, "http-chunked")) {
      head = "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n";
      body = "2;key=value\r\nte\r\n2\r\nst\r\n0\r\nX-Test: a\r\n\r\n";
      expected = NSE_DONE;
    } else if (!strcmp(which, "http-chunk-bad")) {
      head = "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n";
      body = "4\r\ntestxx0\r\n\r\n";
    } else if (!strcmp(which, "http-duplicate"))
      head =
          "HTTP/1.1 200 OK\r\nContent-Length: 4\r\nContent-Length: 4\r\n\r\n";
    else if (!strcmp(which, "http-ambiguous"))
      head = "HTTP/1.1 200 OK\r\nContent-Length: 4\r\nTransfer-Encoding: "
             "chunked\r\n\r\n";
    else if (!strcmp(which, "http-no-length"))
      head = "HTTP/1.1 200 OK\r\n\r\n";
    else if (!strcmp(which, "http-compression"))
      head = "HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: "
             "4\r\n\r\n";
    else if (!strcmp(which, "http-leading-zero"))
      head = "HTTP/1.1 200 OK\r\nContent-Length: 04\r\n\r\n";
    else if (!strcmp(which, "http-fold"))
      head = "HTTP/1.1 200 OK\r\nContent-Length: 4\r\n folded\r\n\r\n";
    else if (!strcmp(which, "http-trailing"))
      body = "testx";
    else if (!strcmp(which, "http-bound")) {
      nse_response_initialize(&response);
      assert(nse_feed(&response, raw, NSE_LIMIT + 1) == NSE_INVALID);
      goto done;
    } else if (!strcmp(which, "http-after-done")) {
      uint32_t n = framed("<r/>");
      assert(decode(raw, n, 5) == NSE_DONE);
      assert(nse_feed(&response, NULL, 0) == NSE_DONE &&
             nse_feed(&response, "x", 1) == NSE_INVALID);
      goto done;
    } else
      assert(0);
    int n = snprintf((char *)raw, sizeof(raw), "%s%s", head, body);
    assert(n > 0);
    assert(decode(raw, (uint32_t)n, 4096) == expected);
    if (expected == NSE_DONE)
      assert(response.body_bytes == 4 && !memcmp(response.body, "test", 4));
  } else if (!strncmp(which, "run-", 4)) {
    uint32_t operation = NSE_SERIAL;
    f.length = framed(START "777" END);
    if (!strcmp(which, "run-write-fail"))
      f.write_fail = 1;
    else if (!strcmp(which, "run-short-write"))
      f.write_short = 1;
    else if (!strcmp(which, "run-read-fail"))
      f.read_fail = 1;
    else if (!strcmp(which, "run-read-unknown"))
      f.read_unknown = 1;
    else if (!strcmp(which, "run-read-zero"))
      f.read_zero = 1;
    else if (!strcmp(which, "run-read-over"))
      f.read_over = 1;
    else if (!strcmp(which, "run-read-budget"))
      f.fragments = 1;
    else if (!strcmp(which, "run-cancel")) {
      operation = NSE_CANCEL;
      const char msg[] = "HTTP/1.1 202 Accepted\r\nContent-Length: 0\r\n\r\n";
      f.length = sizeof(msg) - 1;
      memcpy(raw, msg, f.length);
    } else if (!strcmp(which, "run-refused")) {
      const char msg[] =
          "HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\n\r\n";
      f.length = sizeof(msg) - 1;
      memcpy(raw, msg, f.length);
    } else
      assert(!strcmp(which, "run-success"));
    struct nse_transport t = {&f, write_request, read_reply};
    int r = nse_run(&exchange, &t, operation);
    assert(!!r ==
           (!strcmp(which, "run-success") || !strcmp(which, "run-cancel")));
    assert(f.writes == 1);
    if (f.write_fail || f.write_short)
      assert(!f.reads);
    if (f.fragments)
      assert(f.reads == 256 && exchange.error == 1460);
    unsigned reads = f.reads;
    assert(!nse_run(&exchange, &t, operation) && f.writes == 1 &&
           f.reads == reads);
  } else
    assert(0);
done:
  printf("%s status EWS passed\n", which);
  return 0;
}
