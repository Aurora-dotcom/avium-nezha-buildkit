# SPDX-License-Identifier: Apache-2.0

LOCAL_PATH := device/xiaomi/nezha

# Common device configuration
$(call inherit-product, device/xiaomi/sm8850-common/common.mk)

# Proprietary files
$(call inherit-product, vendor/xiaomi/nezha/nezha-vendor.mk)

# Kernel
ifeq ($(strip $(TARGET_FORCE_PREBUILT_KERNEL)),)
$(call inherit-product, kernel/xiaomi/sm8850/android/nezha-native/device.mk)
endif

# Soong namespaces
PRODUCT_SOONG_NAMESPACES += $(LOCAL_PATH)

# Partitions
PRODUCT_BUILD_PVMFW_IMAGE := false

# Fingerprint
$(call soong_config_set,XIAOMI_BIOMETRICS_FINGERPRINT,QCOM_ULTRASONIC,true)

# Runtime dependencies of proprietary audio and camera libraries
PRODUCT_PACKAGES += \
    libmemunreachable.vendor \
    vendor.qti.hardware.camera.offlinecamera-V2-ndk.vendor

PRODUCT_PRODUCT_PROPERTIES += \
    ro.product.camera.livephoto.support?=3

# XPACNXM camera stack. Preserve an explicit region selected by the product.
PRODUCT_PRODUCT_PROPERTIES += ro.miui.build.region?=cn

# Display
PRODUCT_PACKAGES += \
    vendor.qti.hardware.display.composer3-V4-ndk.vendor

# UWB
PRODUCT_PACKAGES += android.hardware.uwb-V1-ndk.vendor

# Runtime overlays
PRODUCT_PACKAGES += \
    NezhaUdfpsVisualOverlay
PRODUCT_PRODUCT_PROPERTIES += ro.theme_customize=LCC
