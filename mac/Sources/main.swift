import AppKit

@MainActor func start(_ outside: Outside, _ policy: NSApplication.ActivationPolicy) {
    let app = NSApplication.shared, delegate = AppDelegate(outside)
    app.delegate = delegate
    app.setActivationPolicy(policy)
    withExtendedLifetime(delegate) { app.run() }
}

let arguments = Array(CommandLine.arguments.dropFirst())
MainActor.assumeIsolated {
    switch arguments.first {
    // A quick look from a fresh process, used while waiting for Full Disk Access (Outside.freshProcessCanRead). It says yes or
    // no about one fixed file and nothing else, and it takes no path, so there is nothing to point it at.
    case "--can-read": exit(Messages.readable(Messages.home) ? 0 : 1)
#if SELFTEST                                                // only ./build.sh test
    case "--self-test": start(SelfTest(Array(arguments.dropFirst())), .accessory)
#endif
    case let other? where other.hasPrefix("--"): exit(EX_USAGE)      // there are no other options
    default: start(Outside(), .regular)
    }
}
