# Preset patterns from live events

Common screen layouts and return-monitor setups for talks, panels, hybrid
events and LED walls. Use it to suggest presets the rundown does not spell out,
and to pick between layouts. Sources are at the end. The user's own house
rules always win.

## Contents

- [Talks with slides](#talks-with-slides)
- [Which side the camera goes](#which-side-the-camera-goes)
- [Panels](#panels)
- [Remote speakers (hybrid)](#remote-speakers-hybrid)
- [Sign-language interpreters](#sign-language-interpreters)
- [Return monitors](#return-monitors)
- [Wide screens and LED walls](#wide-screens-and-led-walls)
- [Before handing over](#before-handing-over)
- [Sources](#sources)

## Talks with slides

| Situation | Layout | Notes |
|---|---|---|
| Slides only | `full` | The default for most of a talk. |
| Slides, speaker visible | `slide-cam-strip-right` / `-left` | Slide at 75%, camera trimmed to an upright strip. The slide stays large and readable. |
| Speaker matters as much as slides | `split-40-60` | Camera 40%, slide 60%, tops and bottoms lined up [1]. |
| Equal weight | `two-up` | 50/50 [1]. |
| Small speaker in a corner | `pip-br` and others | Covers part of the slide. Check the slide's corners are empty. |
| Two people talking over slides | `slide-two-strips` | Interviewer and guest, or moderator and speaker. |
| Several remote guests and slides | `slide-cams-2x2` | Slide 60%, four guests in the remaining 40% [1]. |
| Sponsor or notice around the picture | `l-bar` | Main picture at 80% in a corner, background left and below [2]. |
| Stage panel in front of the screen | `small-top` | Keeps the lower part of the screen clear. |

A "strip" keeps the camera's 16:9 shape and cuts off the sides, so the speaker
is not squashed. Ask the camera operator to keep the speaker in the middle of
the frame: the sides are hidden.

## Which side the camera goes

The lectern is usually left or right of the screen. Speakers look toward the
slides, so the camera window should sit on the same side as the lectern, as
the audience sees it. Put it on the wrong side and the speaker seems to turn
away from their own slides. Plan both sides; venues differ [3]. That is why
strip layouts come in `-left` and `-right`.

## Panels

| Panelists | Layout |
|---|---|
| 2 | `two-up` |
| 3 | `three-up` (16:9 each) or `panel-3-strips` (taller, room for names below) |
| 4 | `quad` |
| 5 | `panel-5-strips` |
| With slides | `slide-two-strips`, `slide-cams-2x2` |

Names: the strip layouts leave room under the cameras for name captions from a
graphics system; PixelFlow presets do not make text.

## Remote speakers (hybrid)

- A remote speaker on their own: `full` with the meeting PC's input.
- Remote speaker and slides together: `split-40-60` or `two-up`.
- Plan a preset for when a remote feed drops, so the screen is never a black
  box: the same layout with the stage camera, or `full` slides [1].
- The moderator needs to see the remote speaker. Give them a return monitor
  with the remote feed [4].

## Sign-language interpreters

- Make the interpreter large. One broadcast specification puts the interpreter
  at about 1/8 of a 1920x1080 frame, inside the action-safe area, bottom right
  [5]. Research on TV signing calls under 1/4 of the screen width "small" [6].
- Japan: a corner window at the bottom right is common, but some find the left
  side easier to watch. Ask deaf viewers. Do not put important content under
  the window. Light grey or light blue backgrounds are easier to read than dark
  grey [7].
- `sign-side` and `slide-cam-strip-sign` put the interpreter next to the slide,
  not over it, as an upright strip at 25% (HD: 480x810).

## Return monitors

A return (stage or confidence) monitor faces the people on stage. With several,
give each one a job [8][9][10]:

| Monitor | Shows | Source |
|---|---|---|
| Downstage centre | what the audience sees | `same:` the main screen |
| Lectern | current slide, notes, next slide | presenter view from the slide PC, as its own input |
| Downstage side | countdown timer | timer PC or hardware timer |
| Downstage side | prompter | prompter PC |
| Moderator | the remote speaker | meeting PC |
| Green room | the main screen | `same:` the main screen |

- A common pair is two 40-inch screens side by side, one prompter and one copy
  of the slides [9].
- The switcher only routes these pictures. "Next slide", notes and timers come
  from other computers as inputs.
- A P20 has 8 HDMI outputs [11], so one projector plus five returns fits. Check
  the outputs the user actually has.
- One return per role keeps presets simple: in `scenes.json`, set each return
  in `defaults` and change it only in the presets that need it. See
  [`examples/five-returns.json`](../examples/five-returns.json).

## Wide screens and LED walls

- Build content for the wall's real shape. If 16:9 content has to go on a wide
  wall, black bars are better than stretching [12].
- A wide wall often carries slides, live camera close-ups and wide shots
  together [13]. Keep the camera window large enough that faces look natural;
  mixed layouts need room so nothing becomes a tiny box [14].
- Layouts: `wide-center`, `wide-center-cams`, `wide-bg-center-cams`,
  `wide-slide-strips`, `wide-panel-strips`.

## Before handing over

- Test with a plain coloured picture on the slide input: slides with a dark
  background hide edge mistakes [1].
- Recall every preset in PixelFlow before the show.
- Tell the user which presets use a source crop (verify prints a WARN): that
  setting has not been checked on a device yet.

## Sources

1. Streaming Media, "How to Create Custom Picture-by-Picture Looks for Remote Streaming Production" — https://www.streamingmedia.com/Articles/Editorial/Featured-Articles/How-to-Create-Custom-Picture-by-Picture-Looks-for-Remote-Streaming-Production-146166.aspx?pageNum=2
2. Frequency Studio, squeezeback compositions — https://static.frequency.com/studio/product/graphics-compositions-squeezeback.html
3. NCast Presentation Recorder Reference Manual, overlay layout placement — https://www.manualslib.com/manual/893379/Ncast-Pr-720-R.html?page=82
4. Slido blog, hybrid panel with a remote speaker — https://blog.slido.com/?p=14701
5. AMI, ASL Technical Specifications 2026 — https://www.ami.ca/sites/default/files/2026-07/AMI_ASL_Technical%20Specifications%202026.pdf
6. Bosch, Soler & Orero, sign language interpreting on TV (ITU reference paper) — https://www.itu.int/wftp3/accessibility/Collab/SL/Reference/Paper_JAT%20Bosch,%20Soler%20&%20Orero%20.docx
7. 総務省「テレビジョン放送における手話通訳実践に役立つ参考例集」(令和7年3月) — https://www.soumu.go.jp/main_content/001008596.pdf
8. Centric Events, confidence monitors — https://centric.events/?p=4760
9. Endless Events, downstage monitor — https://helloendless.com/?p=21604
10. Teleprompter.com, what is a confidence monitor — https://www.teleprompter.com/blog/what-is-a-confidence-monitor
11. Audio Effetti, P20 product listing (8 x HDMI 2.0 outputs) — https://audioeffetti.com/en/blog/pixelflow-how-to-optimize-your-workflow-with-layer-presets-n181355
12. One of a Kind Event, LED video wall content — https://www.myoneofakindevent.com/?p=5362
13. Skift Meetings, conference content on wide screens — https://meetings.skift.com/?p=7316
14. One of a Kind Event, LED wall size — https://www.myoneofakindevent.com/?p=4977
