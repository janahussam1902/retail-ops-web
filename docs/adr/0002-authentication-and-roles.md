# 0002. Authentication and roles

Status: accepted

Users log in with email and password and get an HS256 JWT. Passwords are hashed
with scrypt.

There are three roles: `admin`, `operator` and `viewer`. Operators and viewers
are limited to the locations in `user_locations`; admins see all of them.

The role, the active flag and the locations are read from the database on each
request, so changes apply immediately. This costs two small queries per request.

The token carries `users.token_version`. A new password or a disabled account raises it,
which ends the open sessions.

Failed logins are counted in `login_attempts`, in the database so that every API
process sees them. The limit is per email and address, so one attacker cannot
lock a user out from everywhere.
