VIDEO STREAMING FILE LOCATION
=============================

The video streaming room serves a prepared MP4 file from THIS folder.

1. Put your video file here and name it exactly:
       videos/sample.mp4

2. Any normal .mp4 works. A short clip (a few seconds to a couple of minutes)
   is enough for the demo and keeps the file small.

3. Do NOT include the .mp4 in the submitted zip if it is large
   (the assignment asks you to exclude large media). Just keep this README
   so the grader knows where the file goes.

The server streams this file at GET /api/stream/video with HTTP Range support
(206 Partial Content), so the browser can seek within the video.
