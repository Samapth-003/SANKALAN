"""Errors that a caller may want to handle."""


class SmritiError(Exception):
    """Base of all errors raised on purpose."""


class NotFound(SmritiError):
    """The memory does not exist in this namespace, or this agent may not see it. The two are not told apart."""


class SensitiveContent(SmritiError):
    """The text holds a secret or a personal number and the policy is to refuse it."""


class ModelMissing(SmritiError):
    """The embedding model files are not where they were expected."""


class NewerDatabase(SmritiError):
    """The file was written by a newer version of SMRITI."""
