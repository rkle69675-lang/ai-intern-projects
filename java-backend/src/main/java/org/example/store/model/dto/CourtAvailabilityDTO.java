package org.example.store.model.dto;

import lombok.*;

import java.io.Serial;
import java.io.Serializable;
import java.time.LocalDate;
import java.util.List;

@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder(toBuilder = true)
@ToString
public class CourtAvailabilityDTO implements Serializable {
    @Serial
    private static final long serialVersionUID = 1L;

    private Long courtId;
    private String courtName;
    private LocalDate date;
    private List<CourtSlotAvailabilityDTO> slots;
}
