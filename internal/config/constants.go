// Copyright (c) 2015-2021 MinIO, Inc.
//
// This file is part of MinIO Object Storage stack
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <http://www.gnu.org/licenses/>.

package config

// Config value separator
const (
	ValueSeparator = ","
)

// Top level common ENVs
const (
	EnvAccessKey    = "ONEBUCKET_ACCESS_KEY"
	EnvSecretKey    = "ONEBUCKET_SECRET_KEY"
	EnvRootUser     = "ONEBUCKET_ROOT_USER"
	EnvRootPassword = "ONEBUCKET_ROOT_PASSWORD"

	// Legacy files
	EnvAccessKeyFile = "ONEBUCKET_ACCESS_KEY_FILE"
	EnvSecretKeyFile = "ONEBUCKET_SECRET_KEY_FILE"

	// Current files
	EnvRootUserFile     = "ONEBUCKET_ROOT_USER_FILE"
	EnvRootPasswordFile = "ONEBUCKET_ROOT_PASSWORD_FILE"

	// Set all config environment variables from 'config.env'
	// if necessary. Overrides all previous settings and also
	// overrides all environment values passed from
	// 'podman run -e ENV=value'
	EnvConfigEnvFile = "ONEBUCKET_CONFIG_ENV_FILE"

	EnvBrowser    = "ONEBUCKET_BROWSER"
	EnvDomain     = "ONEBUCKET_DOMAIN"
	EnvPublicIPs  = "ONEBUCKET_PUBLIC_IPS"
	EnvFSOSync    = "ONEBUCKET_FS_OSYNC"
	EnvArgs       = "ONEBUCKET_ARGS"
	EnvVolumes    = "ONEBUCKET_VOLUMES"
	EnvDNSWebhook = "ONEBUCKET_DNS_WEBHOOK_ENDPOINT"

	EnvSiteName   = "ONEBUCKET_SITE_NAME"
	EnvSiteRegion = "ONEBUCKET_SITE_REGION"

	EnvMinIOSubnetLicense = "ONEBUCKET_SUBNET_LICENSE" // Deprecated Dec 2021
	EnvMinIOSubnetAPIKey  = "ONEBUCKET_SUBNET_API_KEY"
	EnvMinIOSubnetProxy   = "ONEBUCKET_SUBNET_PROXY"

	EnvMinIOCallhomeEnable    = "ONEBUCKET_CALLHOME_ENABLE"
	EnvMinIOCallhomeFrequency = "ONEBUCKET_CALLHOME_FREQUENCY"

	EnvMinIOServerURL             = "ONEBUCKET_SERVER_URL"
	EnvBrowserRedirect            = "ONEBUCKET_BROWSER_REDIRECT" // On by default
	EnvBrowserRedirectURL         = "ONEBUCKET_BROWSER_REDIRECT_URL"
	EnvRootDriveThresholdSize     = "ONEBUCKET_ROOTDRIVE_THRESHOLD_SIZE"
	EnvRootDiskThresholdSize      = "ONEBUCKET_ROOTDISK_THRESHOLD_SIZE" // Deprecated Sep 2023
	EnvBrowserLoginAnimation      = "ONEBUCKET_BROWSER_LOGIN_ANIMATION"
	EnvBrowserSessionDuration     = "ONEBUCKET_BROWSER_SESSION_DURATION" // Deprecated after November 2023
	EnvMinioStsDuration           = "ONEBUCKET_STS_DURATION"
	EnvMinIOLogQueryURL           = "ONEBUCKET_LOG_QUERY_URL"
	EnvMinIOLogQueryAuthToken     = "ONEBUCKET_LOG_QUERY_AUTH_TOKEN"
	EnvMinIOPrometheusURL         = "ONEBUCKET_PROMETHEUS_URL"
	EnvMinIOPrometheusJobID       = "ONEBUCKET_PROMETHEUS_JOB_ID"
	EnvMinIOPrometheusExtraLabels = "ONEBUCKET_PROMETHEUS_EXTRA_LABELS"
	EnvMinIOPrometheusAuthToken   = "ONEBUCKET_PROMETHEUS_AUTH_TOKEN"
	EnvConsoleDebugLogLevel       = "ONEBUCKET_CONSOLE_DEBUG_LOGLEVEL"

	EnvUpdate = "ONEBUCKET_UPDATE"

	EnvEndpoints  = "ONEBUCKET_ENDPOINTS"   // legacy
	EnvWorm       = "ONEBUCKET_WORM"        // legacy
	EnvRegion     = "ONEBUCKET_REGION"      // legacy
	EnvRegionName = "ONEBUCKET_REGION_NAME" // legacy

)

// Expiration Token durations
// These values are used to validate the expiration time range from
// either the exp claim or MINI_STS_DURATION value
const (
	MinExpiration = 900
	MaxExpiration = 31536000
)
