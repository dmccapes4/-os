#pragma once

#include <stddef.h>

void meter_init(void);
void meter_sample(char *line, size_t capacity);
