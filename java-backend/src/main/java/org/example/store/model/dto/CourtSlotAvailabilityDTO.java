package org.example.store.model.dto;

import lombok.*;

import java.io.Serial;
import java.io.Serializable;
import java.time.LocalTime;

@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder(toBuilder = true)
@ToString
public class CourtSlotAvailabilityDTO implements Serializable {
    @Serial
    private static final long serialVersionUID = 1L;

    private LocalTime startTime;
    private LocalTime endTime;
    private long bookedCount;
    private int capacity;
    private boolean available;
}
