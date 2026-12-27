# A guide to try Phantom with

[`httpx-notes.rst`](httpx-notes.rst) is a small guide about HTTPX 0.19.0, written for this
project. **It is outdated on purpose**: three of its ten statements became wrong in 0.20.0. It
is the guide in the pictures of the main README.

The quickest way is [one command](../README.md#try-it-with-one-command). In the app:

1. Open *Guides*, type `0.19.0` as the release and upload the file.
2. Open the guide and press *Read the guide*.
3. Paste this as *What changed*, with `0.20.0` as the name:

   > Redirects are no longer followed by default. The argument allow_redirects has been renamed
   > to follow_redirects, and its default is now False. To follow redirects, pass
   > follow_redirects=True to the request or to the client.

Phantom should find the sentence about redirects, the one about `allow_redirects=False` and the
code example below it. It asks AI models, so the words of a correction differ from time to time.

If you let Phantom open a correction of this file as a draft pull request, close it afterwards
without merging: a corrected guide is no example any more.
