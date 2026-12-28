# ADR-0032 · Installer SSH keepalive publication review

Status: Reviewed on 27 December 2026

Owner: Principal installer session

## Evidence

The publication check classified an OpenSSH global request name as an
email address. Each reviewed source blob uses the string exactly once
as the first argument to the SSH client's SendRequest method. The
call requests a reply with an empty payload to keep the session alive.

## Decision

Record the exact blob and matched text digest for E5 revisions de566523
and 2b5341c2, Y5 revision 4d37afac and combined installer revisions
ea695a97 and bf310bba. All other text and future revisions remain
subject to the full scan. Remove each entry when its blob leaves history.

## Local assembly update

The principal reviewed the 0.3.0 client blob
`6070464b0adff9d0368cc7a9371502a9bd9318ba`. Its single match is the
same unchanged request in the keepalive loop. Record that exact pair
under the same review and removal criteria.

## E5 stock assembly prototype

The 0.4.0 client blob `31ca2af551b5275b9304c7b37e03ddfbdb5541d4` differs from
the reviewed 0.3.0 client only in its version constant. Verified the
same single request and retained the exact match and removal criteria.

## Universal installer 0.5.2

The installer maintainer compared the single match in client blob
`bae0fc94234cfee089aa48117ba76ed960306f10` with the 0.4.0 client.
The SSH keepalive request line is identical. Only the exact blob and
protocol string digest are covered, with the same removal criteria.
