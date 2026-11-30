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
            capabilities = ProviderContract.Capabilities(
                appLaunch = true,
            ),
        ),
    )

    fun forPackage(pkg: String): ProviderModule? =
        all.firstOrNull { pkg in it.packages }

    fun forId(id: String): ProviderModule? =
        all.firstOrNull { it.id == id }
}
