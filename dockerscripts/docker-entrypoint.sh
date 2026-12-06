#!/bin/sh
#

# Make sure the command line starts with the onebucket binary.
#
# - no arguments, or arguments that do not start with a binary name
#   (e.g. "server /data"): prepend onebucket.
# - a leading "minio": existing compose files and charts written for the
#   upstream image invoke `minio server ...`; run onebucket instead so they
#   keep working. The image does not contain a binary named minio.
case "${1}" in
onebucket) ;;
minio)
	shift
	set -- onebucket "$@"
	;;
*)
	set -- onebucket "$@"
	;;
esac

# ONEBUCKET_* names are preferred; the MINIO_* names are accepted as legacy aliases.
MINIO_USERNAME="${ONEBUCKET_USERNAME:-${MINIO_USERNAME}}"
MINIO_GROUPNAME="${ONEBUCKET_GROUPNAME:-${MINIO_GROUPNAME}}"
MINIO_UID="${ONEBUCKET_UID:-${MINIO_UID}}"
MINIO_GID="${ONEBUCKET_GID:-${MINIO_GID}}"

docker_switch_user() {
	if [ -n "${MINIO_USERNAME}" ] && [ -n "${MINIO_GROUPNAME}" ]; then
		if [ -n "${MINIO_UID}" ] && [ -n "${MINIO_GID}" ]; then
			chroot --userspec=${MINIO_UID}:${MINIO_GID} / "$@"
		else
			echo "${MINIO_USERNAME}:x:1000:1000:${MINIO_USERNAME}:/:/sbin/nologin" >>/etc/passwd
			echo "${MINIO_GROUPNAME}:x:1000" >>/etc/group
			chroot --userspec=${MINIO_USERNAME}:${MINIO_GROUPNAME} / "$@"
		fi
	else
		exec "$@"
	fi
}

## DEPRECATED and unsupported - switch to user if applicable.
docker_switch_user "$@"
