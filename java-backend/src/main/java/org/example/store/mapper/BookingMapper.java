package org.example.store.mapper;

import org.example.store.model.dto.BookingCreateRequest;
import org.example.store.model.dto.BookingDTO;
import org.example.store.model.entity.Booking;
import org.example.store.model.entity.Court;
import org.example.store.model.entity.Customer;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.Named;

@Mapper(componentModel = "spring")
public interface BookingMapper {
    @Mapping(source = "court.id", target = "courtId")
    @Mapping(source = "customer.id", target = "customerId")
    BookingDTO toDTO(Booking booking);

    @Mapping(source = "courtId", target = "court", qualifiedByName = "mapCourt")
    @Mapping(source = "customerId", target = "customer", qualifiedByName = "mapCustomer")
    @Mapping(target = "status", ignore = true) // set explicitly by BookingService.create
    Booking toEntity(BookingCreateRequest request);

    @Named("mapCourt")
    default Court mapCourt(Long id) {
        if (id == null) {
            return null;
        }
        Court court = new Court();
        court.setId(id);
        return court;
    }

    @Named("mapCustomer")
    default Customer mapCustomer(Long id) {
        if (id == null) {
            return null;
        }
        Customer customer = new Customer();
        customer.setId(id);
        return customer;
    }
}
