package com.firestarterpro.templartv.provider

import android.content.Intent
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.data.ProviderIds

/**
 * Measured capabilities and public-surface intents for a streaming provider.
 * Unmeasured capabilities remain false.
 */
data class ProviderModule(
    val id: String,
    val label: String,
    val packages: List<String>,
    val flag: Flag,
    val capabilities: ProviderContract.Capabilities,
    val titleLink: (providerContentId: String) -> String? = { null },
    val searchIntent: (query: String) -> Intent? = { null },
)

object ProviderModules {

    val all: List<ProviderModule> = listOf(
        ProviderModule(
            id = ProviderIds.PEACOCK,
            label = "Peacock",
            packages = listOf("com.peacocktv.peacockandroid"),
            flag = Flag.PROVIDER_MODULE_PEACOCK,
            capabilities = ProviderContract.Capabilities(),
        ),
        ProviderModule(
            id = ProviderIds.PRIME_VIDEO,
            label = "Prime Video",
            packages = listOf("com.amazon.amazonvideo.livingroom", "com.amazon.avod.thirdpartyclient"),
            flag = Flag.PROVIDER_MODULE_PRIME_VIDEO,
            capabilities = ProviderContract.Capabilities(),
        ),
        ProviderModule(
            id = ProviderIds.YOUTUBE,
            label = "YouTube",
            packages = listOf("com.google.android.youtube.tv", "com.google.android.youtube"),
            flag = Flag.PROVIDER_MODULE_YOUTUBE,
            capabilities = ProviderContract.Capabilities(),
        ),
        ProviderModule(
            id = ProviderIds.PARAMOUNT_PLUS,
            label = "Paramount+",
            packages = listOf("com.cbs.ott"),
            flag = Flag.PROVIDER_MODULE_PARAMOUNT_PLUS,
            capabilities = ProviderContract.Capabilities(),
        ),
    )

    fun forPackage(pkg: String): ProviderModule? =
        all.firstOrNull { pkg in it.packages }

    fun forId(id: String): ProviderModule? =
        all.firstOrNull { it.id == id }
}
