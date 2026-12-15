# Warnings from users, later

Status: plan, 2026-12-15. Nothing is built and nothing is sent. It waits for
the two decisions at the end.

## Goal

Learn what breaks on other people's Macs, without learning anything about the
people. We start from the trail we already keep for ourselves
([docs/warnings.md](../warnings.md)): it holds no words, paths, names or keys.

We would be able to ask:

- which warnings do many installations see?
- did a release make one appear or go away?

We would not be able to ask who saw it, or what they were doing.

## Consent

Reuse the desktop app's existing opt-in ([docs/analytics.md](../analytics.md)):
the menu bar's **Share optional usage analytics**. It is off by default, it
discards its ID when turned off, and **Exclude this device** overrides it.
Source runs and unconfigured builds send nothing.

**A yes given earlier does not cover warnings.** Those people agreed to a
list of events, and `docs/analytics.md` tells them automatic exceptions are
off. So the stored preference gets a consent version. Anyone who said yes
before is asked once more, and until they answer only the old events are sent.

The question names what is sent and links to the field list below. A **Show
what would be sent** item opens the exact records, before and after the yes.

## What is sent

The trail's fields, and nothing else:

| Field | Sent as |
|---|---|
| `t` | rounded down to the hour |
| `version`, `kind`, `source` | as in the trail |
| `detail`: `exception`, `cause`, `errno`, `http_status`, `message`, `action`, `failing`, `role`, `from`, `to`, `line` | as in the trail |

PostHog also needs an event name (`app_warning`) and an ID. The ID is
**random and new every day**, and separate from the usage-analytics ID. One
installation can be counted once a day, but not followed from day to day or
matched to its usage events.

Not sent: the operating system's version, the Mac's model, the language, the
time zone, how many conversations there are, the raw text of a warning, or
the daemon's log.

## How identifying content is kept out

Each layer works if the one before it fails:

1. **The trail is built from lists.** `warning_log.py` writes constants from
   our code and exception class names, never the warning's text.
2. **The sender checks again.** It drops any record with an unknown field or a
   value that is not on the lists, which ship with the app as one file that
   both sides read. `tools/warnings_report.py` already does this more loosely,
   by the shape of a value.
3. **PostHog gets no extras.** `desktop/analytics.js` allows only listed event
   names today; `app_warning` gets a list of properties too. GeoIP and
   automatic exceptions stay off, and no person profiles are made.
4. **Tests.** The leak tests (words, paths, names, keys, addresses in every
   place a warning quotes something) also run against what is sent.

**Still visible to PostHog:** the IP address of the request, as with any
request. Turn on the project's setting that discards it, and check on a test
event that it is gone, before anyone else's data arrives.

**If something gets through anyway:** stop sending in the next release, delete
the events (below), add the case to the leak tests, and say so in the release
notes.

## Limits

- **Sampling:** none at first. The app has few users, and a rare warning is
  exactly what sampling would lose. Start sampling by installation when the
  volume asks for it.
- **At most 20 warnings a day per installation, and 3 identical ones.** We ask
  how many people see a warning, not how often. 1,000 installations would
  send at most 600,000 a month.
- **Once an hour, best effort.** A failed send is dropped. Nothing waits for it.
- **Only new records.** Nothing from before the yes is sent.

## Where it goes and who reads it

- **Sender:** the Electron main process. It already holds the PostHog client,
  the consent and the exclusion marker. It reads the trail file; the daemon
  never talks to PostHog.
- **Destination:** a PostHog project of its own, apart from usage analytics.
  Access, retention and deletion can then be set for warnings alone.
- **Readers:** the project's owner, and agents working for them through
  PostHog's MCP with the owner's sign-in. The capture token inside the app can
  write, not read.

## Deleting

- **Turning it off** stops sending at once and drops what was not sent yet.
- **By age:** delete after 90 days. Check which retention settings the plan
  includes; if none fits, a monthly job deletes by date.
- **On request:** the app keeps its own daily IDs for those 90 days and shows
  them under **Show what would be sent**. Someone who wants their warnings gone
  sends us those IDs. We never need a name. Before building, check that
  PostHog can delete events by ID when there is no person profile.
- **Everything:** delete the project.

## Steps

1. Review our own trail daily. Fix what it finds, and stop reporting what is
   not a failure.
2. Build the sender with its tests, sending to a test project from our own
   machines only.
3. Compare what arrived with the local trail, field by field. Check the IP
   address is gone and try a deletion.
4. Update `docs/analytics.md` and the question's wording, then release.

## Decisions

1. **One switch or two?** *Recommended: one.* The existing switch covers usage
   and warnings, and everyone who said yes before is asked again. A second
   switch is more precise, but fewer people would find it.
2. **When do we start?** *Recommended: after four weeks of our own trail,*
   with no private content in it and its most frequent warnings fixed.
   Otherwise the first thing users send us is what we already know.
