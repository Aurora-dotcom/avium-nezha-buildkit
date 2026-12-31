# SPDX-License-Identifier: Apache-2.0

# SPDX-License-Identifier: Apache-2.0

# Base product
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# AviumUI
$(call inherit-product, vendor/avium/config/common_full_phone.mk)

# Device
$(call inherit-product, device/xiaomi/nezha/device.mk)

# Device identifiers
PRODUCT_NAME := avium_nezha
PRODUCT_DEVICE := nezha
PRODUCT_BRAND := Xiaomi
PRODUCT_MANUFACTURER := xiaomi
PRODUCT_MODEL := Xiaomi 17 Ultra

PRODUCT_GMS_CLIENTID_BASE := android-xiaomi

# AviumUI device info (shown in Settings -> About phone)
AVIUM_MAINTAINER := Unknown
AVIUM_SETTINGS_SOC_MODEL_NAME := Snapdragon 8 Elite Gen 5
AVIUM_SETTINGS_DEVICE_CODENAME := Xiaomi 17 Ultra (nezha)
AVIUM_IS_OFFICIAL := false

# Optional local debugging configuration
$(call inherit-product-if-exists, device/xiaomi/nezha/debug-adb-local/product.mk)
